class FoodNutritionProfile {
  const FoodNutritionProfile({
    required this.energyKcal,
    required this.sugarsG,
    required this.saturatedFatG,
    required this.sodiumMg,
    required this.fiberG,
    required this.proteinG,
    required this.fruitsVegNutsPct,
  });

  final double energyKcal;
  final double sugarsG;
  final double saturatedFatG;
  final double sodiumMg;
  final double fiberG;
  final double proteinG;
  final double fruitsVegNutsPct;
}

class ProductDetail {
  const ProductDetail({
    required this.barcode,
    required this.name,
    required this.domain,
    required this.isOrganic,
    required this.verificationStatus,
    this.brand,
    this.ratingBand,
    this.nutrition,
  });

  final String barcode;
  final String name;
  final String? brand;
  final String domain; // 'FOOD' or 'COSMETIC'
  final bool isOrganic;
  final String? ratingBand;
  final String verificationStatus;
  final FoodNutritionProfile? nutrition;
}