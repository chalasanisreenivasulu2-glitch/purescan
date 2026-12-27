package main

import (
	"context"
	"encoding/json"
	"errors"
	"log"
	"net/http"
	"os"
	"os/signal"
	"syscall"
	"time"

	"github.com/go-chi/chi/v5"
	"github.com/go-chi/chi/v5/middleware"
	"github.com/jackc/pgx/v5"
	"github.com/jackc/pgx/v5/pgxpool"
	"github.com/redis/go-redis/v9"
)

type NutritionProfile struct {
	EnergyKcal       *float64 `json:"energy_kcal,omitempty"`
	SugarsG          *float64 `json:"sugars_g,omitempty"`
	SaturatedFatG    *float64 `json:"saturated_fat_g,omitempty"`
	SodiumMg         *float64 `json:"sodium_mg,omitempty"`
	FiberG           *float64 `json:"fiber_g,omitempty"`
	ProteinG         *float64 `json:"protein_g,omitempty"`
	FruitsVegNutsPct *float64 `json:"fruits_veg_nuts_pct,omitempty"`
}

type ProductResponse struct {
	Barcode            string            `json:"barcode"`
	Name               string            `json:"name"`
	Brand              *string           `json:"brand,omitempty"`
	Domain             string            `json:"domain"`
	CategoryID         *int              `json:"category_id,omitempty"`
	IsOrganic          bool              `json:"is_organic"`
	ImageURL           *string           `json:"image_url,omitempty"`
	HealthScore        *int16            `json:"health_score,omitempty"`
	RatingBand         *string           `json:"rating_band,omitempty"`
	ScoreBreakdown     json.RawMessage   `json:"score_breakdown,omitempty"`
	VerificationStatus string            `json:"verification_status"`
	Nutrition          *NutritionProfile `json:"nutrition,omitempty"`
}

func getEnv(key, fallback string) string {
	if v := os.Getenv(key); v != "" {
		return v
	}
	return fallback
}

func main() {
	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()

	pgDSN := getEnv("DATABASE_URL", "postgres://scanner_user:scanner_password@localhost:5432/health_scanner?sslmode=disable")
	redisAddr := getEnv("REDIS_ADDR", "localhost:6379")
	addr := getEnv("READ_API_ADDR", ":8080")

	pool, err := pgxpool.New(ctx, pgDSN)
	if err != nil {
		log.Fatalf("failed to create pgx pool: %v", err)
	}
	defer pool.Close()

	rdb := redis.NewClient(&redis.Options{
		Addr: redisAddr,
	})
	defer rdb.Close()

	r := chi.NewRouter()
	r.Use(middleware.RequestID)
	r.Use(middleware.RealIP)
	r.Use(middleware.Recoverer)
	r.Use(middleware.Timeout(10 * time.Second))

	r.Get("/healthz", func(w http.ResponseWriter, r *http.Request) {
		pingCtx, cancel := context.WithTimeout(r.Context(), 2*time.Second)
		defer cancel()

		if err := pool.Ping(pingCtx); err != nil {
			http.Error(w, "postgres unavailable", http.StatusServiceUnavailable)
			return
		}
		if err := rdb.Ping(pingCtx).Err(); err != nil {
			http.Error(w, "redis unavailable", http.StatusServiceUnavailable)
			return
		}

		w.Header().Set("Content-Type", "application/json")
		_, _ = w.Write([]byte(`{"status":"ok"}`))
	})

	r.Get("/v1/products/{barcode}", func(w http.ResponseWriter, r *http.Request) {
		barcode := chi.URLParam(r, "barcode")
		if barcode == "" {
			w.Header().Set("Content-Type", "application/json")
			w.WriteHeader(http.StatusBadRequest)
			_, _ = w.Write([]byte(`{"error":"missing_barcode"}`))
			return
		}

		cacheKey := "product:v2:" + barcode
		if cached, err := rdb.Get(r.Context(), cacheKey).Bytes(); err == nil && len(cached) > 0 {
			w.Header().Set("Content-Type", "application/json")
			w.Header().Set("X-Cache", "HIT")
			_, _ = w.Write(cached)
			return
		}

		query := `
SELECT
	p.barcode,
	p.name,
	p.brand,
	p.domain,
	p.category_id,
	COALESCE(p.is_organic, false),
	p.image_url,
	p.health_score,
	p.rating_band,
	COALESCE(p.score_breakdown, '{}'::jsonb),
	COALESCE(p.verification_status, 'PENDING'),
	n.barcode,
	n.energy_kcal,
	n.sugars_g,
	n.saturated_fat_g,
	n.sodium_mg,
	n.fiber_g,
	n.protein_g,
	n.fruits_veg_nuts_pct
FROM public.products p
LEFT JOIN public.food_nutrition_profiles n ON n.barcode = p.barcode
WHERE p.barcode = $1
LIMIT 1
`

		var p ProductResponse
		var nutritionBarcode *string
		var nutrition NutritionProfile

		err := pool.QueryRow(r.Context(), query, barcode).Scan(
			&p.Barcode,
			&p.Name,
			&p.Brand,
			&p.Domain,
			&p.CategoryID,
			&p.IsOrganic,
			&p.ImageURL,
			&p.HealthScore,
			&p.RatingBand,
			&p.ScoreBreakdown,
			&p.VerificationStatus,
			&nutritionBarcode,
			&nutrition.EnergyKcal,
			&nutrition.SugarsG,
			&nutrition.SaturatedFatG,
			&nutrition.SodiumMg,
			&nutrition.FiberG,
			&nutrition.ProteinG,
			&nutrition.FruitsVegNutsPct,
		)
		if err != nil {
			if errors.Is(err, pgx.ErrNoRows) {
				w.Header().Set("Content-Type", "application/json")
				w.WriteHeader(http.StatusNotFound)
				_, _ = w.Write([]byte(`{"error":"product_not_found","barcode":"` + barcode + `"}`))
				return
			}
			log.Printf("query error for barcode %s: %v", barcode, err)
			w.Header().Set("Content-Type", "application/json")
			w.WriteHeader(http.StatusInternalServerError)
			_, _ = w.Write([]byte(`{"error":"internal_db_error"}`))
			return
		}

		if nutritionBarcode != nil {
			p.Nutrition = &nutrition
		}

		payload, err := json.Marshal(p)
		if err != nil {
			w.Header().Set("Content-Type", "application/json")
			w.WriteHeader(http.StatusInternalServerError)
			_, _ = w.Write([]byte(`{"error":"json_encode_error"}`))
			return
		}

		_ = rdb.Set(r.Context(), cacheKey, payload, 15*time.Minute).Err()

		w.Header().Set("Content-Type", "application/json")
		w.Header().Set("X-Cache", "MISS")
		_, _ = w.Write(payload)
	})

	srv := &http.Server{
		Addr:              addr,
		Handler:           r,
		ReadHeaderTimeout: 5 * time.Second,
	}

	go func() {
		log.Printf("Read API listening on %s", addr)
		if err := srv.ListenAndServe(); err != nil && !errors.Is(err, http.ErrServerClosed) {
			log.Fatalf("server error: %v", err)
		}
	}()

	<-ctx.Done()
	shutdownCtx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()
	_ = srv.Shutdown(shutdownCtx)
}