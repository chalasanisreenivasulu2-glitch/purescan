import 'package:flutter/material.dart';
import 'product_models.dart';

class ProductDetailCard extends StatelessWidget {
  const ProductDetailCard({
    super.key,
    required this.product,
  });

  final ProductDetail product;

  @override
  Widget build(BuildContext context) {
    final isCosmetic = product.domain.toUpperCase() == 'COSMETIC';
    final nutrition = product.nutrition;

    return Card(
      margin: const EdgeInsets.all(16),
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              product.name,
              style: Theme.of(context).textTheme.titleLarge,
            ),
            if (product.brand != null && product.brand!.isNotEmpty) ...[
              const SizedBox(height: 4),
              Text(product.brand!),
            ],
            const SizedBox(height: 8),
            Wrap(
              spacing: 8,
              children: [
                Chip(label: Text(product.domain)),
                Chip(label: Text(product.ratingBand ?? 'UNRATED')),
                Chip(label: Text(product.verificationStatus)),
              ],
            ),
            const SizedBox(height: 12),
            if (isCosmetic)
              const Text(
                'Personal care / cosmetic item — nutrition facts do not apply.',
              )
            else if (nutrition == null)
              const Text(
                'Nutrition per 100g/ml is not yet available for this food item.',
              )
            else
              _NutritionGrid(nutrition: nutrition),
          ],
        ),
      ),
    );
  }
}

class _NutritionGrid extends StatelessWidget {
  const _NutritionGrid({required this.nutrition});

  final FoodNutritionProfile nutrition;

  @override
  Widget build(BuildContext context) {
    return Wrap(
      spacing: 12,
      runSpacing: 8,
      children: [
        _MetricTile(label: 'Energy', value: '${nutrition.energyKcal.round()} kcal'),
        _MetricTile(label: 'Sodium', value: '${nutrition.sodiumMg.round()} mg'),
        _MetricTile(label: 'Sugars', value: '${nutrition.sugarsG} g'),
        _MetricTile(label: 'Sat. Fat', value: '${nutrition.saturatedFatG} g'),
        _MetricTile(label: 'Fiber', value: '${nutrition.fiberG} g'),
        _MetricTile(label: 'Protein', value: '${nutrition.proteinG} g'),
      ],
    );
  }
}

class _MetricTile extends StatelessWidget {
  const _MetricTile({required this.label, required this.value});

  final String label;
  final String value;

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      mainAxisSize: MainAxisSize.min,
      children: [
        Text(label, style: Theme.of(context).textTheme.labelSmall),
        Text(value, style: Theme.of(context).textTheme.bodyMedium),
      ],
    );
  }
}