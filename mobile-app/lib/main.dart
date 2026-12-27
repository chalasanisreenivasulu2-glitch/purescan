import 'dart:convert';
import 'package:material_ui/material_ui.dart';
import 'package:http/http.dart' as http;
import 'package:mobile_scanner/mobile_scanner.dart';

void main() {
  runApp(const HealthScannerApp());
}

class HealthScannerApp extends StatelessWidget {
  const HealthScannerApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Health & Cosmetic Scanner',
      theme: ThemeData(colorSchemeSeed: Colors.teal, useMaterial3: true),
      home: const ScannerHomePage(),
    );
  }
}

class ScannerHomePage extends StatefulWidget {
  const ScannerHomePage({super.key});

  @override
  State<ScannerHomePage> createState() => _ScannerHomePageState();
}

class _ScannerHomePageState extends State<ScannerHomePage> {
  final TextEditingController _barcodeController =
      TextEditingController(text: '3017620422003');
  final TextEditingController _baseUrlController =
      TextEditingController(text: 'http://localhost:8080');

  String _status = 'Ready';
  Map<String, dynamic>? _productData;
  String? _cacheHeader;
  bool _loading = false;

  Future<void> _lookupBarcode(String barcode) async {
    final clean = barcode.trim();
    if (clean.isEmpty) return;

    setState(() {
      _loading = true;
      _status = 'Looking up $clean...';
    });

    try {
      final base = _baseUrlController.text.trim().replaceAll(RegExp(r'/+$'), '');
      final uri = Uri.parse('$base/v1/products/$clean');
      final res = await http.get(uri);

      setState(() {
        _cacheHeader = res.headers['x-cache'];
        if (res.statusCode == 200) {
          _productData = jsonDecode(res.body) as Map<String, dynamic>;
          _status = 'Found ($clean)';
        } else {
          _productData = null;
          _status = 'HTTP ${res.statusCode}: ${res.body}';
        }
      });
    } catch (e) {
      setState(() {
        _productData = null;
        _status = 'Error: $e';
      });
    } finally {
      setState(() {
        _loading = false;
      });
    }
  }

  @override
  void dispose() {
    _barcodeController.dispose();
    _baseUrlController.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Health & Cosmetic Scanner')),
      body: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            TextField(
              controller: _baseUrlController,
              decoration: const InputDecoration(
                labelText: 'Read API Base URL',
                border: OutlineInputBorder(),
              ),
            ),
            const SizedBox(height: 12),
            Row(
              children: [
                Expanded(
                  child: TextField(
                    controller: _barcodeController,
                    decoration: const InputDecoration(
                      labelText: 'Barcode',
                      border: OutlineInputBorder(),
                    ),
                  ),
                ),
                const SizedBox(width: 8),
                ElevatedButton(
                  onPressed: _loading
                      ? null
                      : () => _lookupBarcode(_barcodeController.text),
                  child: const Text('Lookup'),
                ),
              ],
            ),
            const SizedBox(height: 12),
            SizedBox(
              height: 180,
              child: ClipRRect(
                borderRadius: BorderRadius.circular(12),
                child: MobileScanner(
                  onDetect: (capture) {
                    final code = capture.barcodes.firstOrNull?.rawValue;
                    if (code != null && !_loading && code != _barcodeController.text) {
                      _barcodeController.text = code;
                      _lookupBarcode(code);
                    }
                  },
                ),
              ),
            ),
            const SizedBox(height: 12),
            Text('Status: $_status${_cacheHeader != null ? ' | X-Cache: $_cacheHeader' : ''}'),
            const SizedBox(height: 8),
            Expanded(
              child: _productData == null
                  ? const SizedBox.shrink()
                  : Card(
                      child: Padding(
                        padding: const EdgeInsets.all(12),
                        child: SingleChildScrollView(
                          child: Text(const JsonEncoder.withIndent('  ').convert(_productData)),
                        ),
                      ),
                    ),
            ),
          ],
        ),
      ),
    );
  }
}