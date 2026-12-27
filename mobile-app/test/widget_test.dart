import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:health_scanner/features/product_detail/product_detail_card.dart';
import 'package:health_scanner/features/product_detail/product_models.dart';

void main() {
  Widget wrapCard(ProductDetail product) {
    return MaterialApp(
      home: Scaffold(
        body: SingleChildScrollView(
          child: ProductDetailCard(product: product),
        ),
      ),
    );
  }

  testWidgets('renders per-100g nutrition grid for FOOD with profile',
      (tester) async {
    const product = ProductDetail(
      barcode: '8901725121011',
      name: 'Maggi Masala Noodles',
      brand: 'Nestle',
      domain: 'FOOD',
      isOrganic: false,
      ratingBand: 'POOR',
      verificationStatus: 'VERIFIED',
      nutrition: FoodNutritionProfile(
        energyKcal: 380,
        sugarsG: 2.1,
        saturatedFatG: 6.4,
        sodiumMg: 980,
        fiberG: 3.0,
        proteinG: 8.5,
        fruitsVegNutsPct: 12,
      ),
    );

    await tester.pumpWidget(wrapCard(product));

    expect(find.text('Maggi Masala Noodles'), findsOneWidget);
    expect(find.text('380 kcal'), findsOneWidget);
    expect(find.text('980 mg'), findsOneWidget);
  });

  testWidgets('renders fallback notice for FOOD with null nutrition',
      (tester) async {
    const product = ProductDetail(
      barcode: '0000000000001',
      name: 'Unprofiled Snack',
      domain: 'FOOD',
      isOrganic: false,
      verificationStatus: 'PENDING',
      nutrition: null,
    );

    await tester.pumpWidget(wrapCard(product));

    expect(
      find.text('Nutrition per 100g/ml is not yet available for this food item.'),
      findsOneWidget,
    );
  });

  testWidgets('renders cosmetic notice for COSMETIC item', (tester) async {
    const product = ProductDetail(
      barcode: '8901030865123',
      name: 'Face Wash',
      domain: 'COSMETIC',
      isOrganic: false,
      verificationStatus: 'VERIFIED',
      nutrition: null,
    );

    await tester.pumpWidget(wrapCard(product));

    expect(find.text('UNRATED'), findsOneWidget);
    expect(
      find.text('Personal care / cosmetic item — nutrition facts do not apply.'),
      findsOneWidget,
    );
  });
}