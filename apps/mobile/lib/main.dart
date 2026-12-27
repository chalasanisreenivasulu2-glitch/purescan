import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:http/http.dart' as http;

void main() {
  runApp(const HealthScannerApp());
}

class HealthScannerApp extends StatelessWidget {
  const HealthScannerApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Health Scanner',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
        colorScheme: ColorScheme.fromSeed(seedColor: Colors.teal),
        useMaterial3: true,
      ),
      home: const ScannerHomePage(),
    );
  }
}

class ProductLookupResult {
  const ProductLookupResult({
    required this.product,
    required this.cacheStatus,
  });

  final Map<String, dynamic> product;
  final String cacheStatus;
}

class ScannerHomePage extends StatefulWidget {
  const ScannerHomePage({super.key});

  @override
  State<ScannerHomePage> createState() => _ScannerHomePageState();
}

class _ScannerHomePageState extends State<ScannerHomePage> {
  final TextEditingController _baseUrlController = TextEditingController(
    text: 'http://localhost:8080',
  );
  final TextEditingController _barcodeController = TextEditingController(
    text: '3017620422003',
  );

  bool _isLoading = false;
  String? _errorMessage;
  ProductLookupResult? _result;

  @override
  void dispose() {
    _baseUrlController.dispose();
    _barcodeController.dispose();
    super.dispose();
  }

  String _normalizedBaseUrl() {
    final raw = _baseUrlController.text.trim();
    if (raw.endsWith('/')) {
      return raw.substring(0, raw.length - 1);
    }
    return raw;
  }

  Future<void> _lookupBarcode(String rawBarcode) async {
    final barcode = rawBarcode.trim();
    if (barcode.isEmpty) {
      setState(() {
        _errorMessage = 'Enter a barcode to look up.';
      });
      return;
    }

    setState(() {
      _isLoading = true;
      _errorMessage = null;
    });

    final uri = Uri.parse('${_normalizedBaseUrl()}/v1/products/$barcode');

    try {
      final response = await http
          .get(uri, headers: {'Accept': 'application/json'})
          .timeout(const Duration(seconds: 10));

      final cacheHeader =
          response.headers['x-cache'] ?? response.headers['X-Cache'] ?? 'NONE';

      if (response.statusCode == 200) {
        final decoded = jsonDecode(response.body);
        if (decoded is Map<String, dynamic>) {
          setState(() {
            _result = ProductLookupResult(
              product: decoded,
              cacheStatus: cacheHeader,
            );
            _errorMessage = null;
          });
        } else {
          setState(() {
            _errorMessage = 'Unexpected JSON format from Read API.';
          });
        }
      } else if (response.statusCode == 404) {
        setState(() {
          _result = null;
          _errorMessage = 'Product not found for barcode $barcode (HTTP 404).';
        });
      } else {
        setState(() {
          _result = null;
          _errorMessage =
              'Read API error ${response.statusCode}: ${response.body}';
        });
      }
    } catch (e) {
      setState(() {
        _result = null;
        _errorMessage = 'Network error calling $uri: $e';
      });
    } finally {
      if (mounted) {
        setState(() {
          _isLoading = false;
        });
      }
    }
  }

  Color _bandColor(String? band) {
    switch ((band ?? '').toUpperCase()) {
      case 'EXCELLENT':
        return Colors.green.shade700;
      case 'GOOD':
        return Colors.teal.shade700;
      case 'POOR':
        return Colors.orange.shade800;
      case 'BAD':
        return Colors.red.shade700;
      default:
        return Colors.blueGrey.shade700;
    }
  }

  Widget _buildProductCard(ProductLookupResult res) {
    final p = res.product;
    final name = (p['name'] ?? 'Unknown Product').toString();
    final brand = (p['brand'] ?? 'Unbranded').toString();
    final domain = (p['domain'] ?? 'FOOD').toString();
    final barcode = (p['barcode'] ?? '').toString();
    final isOrganic = p['is_organic'] == true;
    final score = p['health_score'];
    final ratingBand = p['rating_band']?.toString();
    final status = (p['verification_status'] ?? 'PENDING').toString();
    final breakdown = p['score_breakdown'];

    return Card(
      elevation: 2,
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        name,
                        style: Theme.of(context).textTheme.titleLarge,
                      ),
                      const SizedBox(height: 4),
                      Text(
                        '$brand  •  $domain  •  $barcode',
                        style: Theme.of(context).textTheme.bodyMedium,
                      ),
                    ],
                  ),
                ),
                Chip(
                  label: Text('X-Cache: ${res.cacheStatus}'),
                ),
              ],
            ),
            const SizedBox(height: 12),
            Wrap(
              spacing: 8,
              runSpacing: 8,
              children: [
                Chip(
                  backgroundColor: _bandColor(ratingBand).withValues(alpha: 0.14),
                  label: Text(
                    'Score: ${score ?? '-'} / 100 (${ratingBand ?? 'N/A'})',
                    style: TextStyle(
                      color: _bandColor(ratingBand),
                      fontWeight: FontWeight.w600,
                    ),
                  ),
                ),
                Chip(
                  label: Text(isOrganic ? 'Organic: Yes' : 'Organic: No'),
                ),
                Chip(
                  label: Text('Status: $status'),
                ),
              ],
            ),
            if (breakdown != null) ...[
              const SizedBox(height: 14),
              Text(
                'Score Breakdown',
                style: Theme.of(context).textTheme.titleSmall,
              ),
              const SizedBox(height: 6),
              Container(
                width: double.infinity,
                padding: const EdgeInsets.all(12),
                decoration: BoxDecoration(
                  color: Theme.of(context).colorScheme.surfaceContainerHighest,
                  borderRadius: BorderRadius.circular(8),
                ),
                child: SelectableText(
                  const JsonEncoder.withIndent('  ').convert(breakdown),
                  style: const TextStyle(fontFamily: 'monospace', fontSize: 12),
                ),
              ),
            ],
          ],
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('Health Scanner'),
      ),
      body: SingleChildScrollView(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            TextField(
              controller: _baseUrlController,
              decoration: const InputDecoration(
                labelText: 'Read API Base URL',
                helperText: 'Use http://localhost:8080 on desktop or http://10.0.2.2:8080 on Android emulator',
                border: OutlineInputBorder(),
              ),
            ),
            const SizedBox(height: 12),
            Row(
              children: [
                Expanded(
                  child: TextField(
                    controller: _barcodeController,
                    keyboardType: TextInputType.number,
                    decoration: const InputDecoration(
                      labelText: 'Barcode (GTIN / EAN-13)',
                      border: OutlineInputBorder(),
                    ),
                    onSubmitted: _lookupBarcode,
                  ),
                ),
                const SizedBox(width: 8),
                FilledButton.icon(
                  onPressed: _isLoading
                      ? null
                      : () => _lookupBarcode(_barcodeController.text),
                  icon: const Icon(Icons.search),
                  label: const Text('Lookup'),
                ),
              ],
            ),
            const SizedBox(height: 8),
            Align(
              alignment: Alignment.centerLeft,
              child: OutlinedButton.icon(
                onPressed: _isLoading
                    ? null
                    : () => _lookupBarcode('3017620422003'),
                icon: const Icon(Icons.qr_code_scanner),
                label: const Text('Test Sample Barcode (3017620422003)'),
              ),
            ),
            const SizedBox(height: 16),
            if (_isLoading)
              const Center(
                child: Padding(
                  padding: EdgeInsets.all(24),
                  child: CircularProgressIndicator(),
                ),
              ),
            if (_errorMessage != null)
              Card(
                color: Theme.of(context).colorScheme.errorContainer,
                child: Padding(
                  padding: const EdgeInsets.all(14),
                  child: Text(
                    _errorMessage!,
                    style: TextStyle(
                      color: Theme.of(context).colorScheme.onErrorContainer,
                    ),
                  ),
                ),
              ),
            if (_result != null) _buildProductCard(_result!),
          ],
        ),
      ),
    );
  }
}