
class FoodNutritionProfile {
  final double? energyKcal;
  final double? sugarsG;
  final double? saturatedFatG;
  final double? sodiumMg;
  final double? fiberG;
  final double? proteinG;
  final double? fruitsVegNutsPct;

  const FoodNutritionProfile({
    this.energyKcal,
    this.sugarsG,
    this.saturatedFatG,
    this.sodiumMg,
    this.fiberG,
    this.proteinG,
    this.fruitsVegNutsPct,
  });

  factory FoodNutritionProfile.fromJson(Map<String, dynamic> json) {
    double? toDouble(dynamic value) {
      if (value == null) return null;
      if (value is num) return value.toDouble();
      return double.tryParse(value.toString());
    }

    return FoodNutritionProfile(
      energyKcal: toDouble(json['energy_kcal']),
      sugarsG: toDouble(json['sugars_g']),
      saturatedFatG: toDouble(json['saturated_fat_g']),
      sodiumMg: toDouble(json['sodium_mg']),
      fiberG: toDouble(json['fiber_g']),
      proteinG: toDouble(json['protein_g']),
      fruitsVegNutsPct: toDouble(json['fruits_veg_nuts_pct']),
    );
  }

  bool get hasAnyMacro =>
      energyKcal != null ||
      sugarsG != null ||
      saturatedFatG != null ||
      sodiumMg != null ||
      fiberG != null ||
      proteinG != null ||
      fruitsVegNutsPct != null;
}

class ProductDetail {
  final String barcode;
  final String name;
  final String? brand;
  final String domain; // 'FOOD' | 'COSMETIC'
  final bool isOrganic;
  final String? imageUrl;
  final int? healthScore;
  final String? ratingBand; // 'EXCELLENT' | 'GOOD' | 'POOR' | 'BAD' | null
  final String verificationStatus;
  final FoodNutritionProfile? nutrition;

  const ProductDetail({
    required this.barcode,
    required this.name,
    this.brand,
    required this.domain,
    required this.isOrganic,
    this.imageUrl,
    this.healthScore,
    this.ratingBand,
    required this.verificationStatus,
    this.nutrition,
  });

  bool get isFood => domain.toUpperCase() == 'FOOD';

  factory ProductDetail.fromJson(Map<String, dynamic> json) {
    final rawNutrition = json['nutrition'];
    final nutritionMap = rawNutrition is Map<String, dynamic>
        ? rawNutrition
        : (rawNutrition is Map ? rawNutrition.cast<String, dynamic>() : null);

    int? toInt(dynamic value) {
      if (value == null) return null;
      if (value is int) return value;
      if (value is num) return value.toInt();
      return int.tryParse(value.toString());
    }

    return ProductDetail(
      barcode: (json['barcode'] ?? '').toString(),
      name: (json['name'] ?? 'Unknown Product').toString(),
      brand: json['brand']?.toString(),
      domain: (json['domain'] ?? 'FOOD').toString(),
      isOrganic: json['is_organic'] == true,
      imageUrl: json['image_url']?.toString(),
      healthScore: toInt(json['health_score']),
      ratingBand: json['rating_band']?.toString(),
      verificationStatus: (json['verification_status'] ?? 'PENDING').toString(),
      nutrition: nutritionMap != null
          ? FoodNutritionProfile.fromJson(nutritionMap)
          : null,
    );
  }
}