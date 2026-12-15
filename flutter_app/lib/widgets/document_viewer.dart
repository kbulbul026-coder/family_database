import 'dart:io';
import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:open_filex/open_filex.dart';
import 'package:printing/printing.dart';
import 'package:share_plus/share_plus.dart';

import '../services/family_service.dart';
import '../services/offline_cache_service.dart';

Future<DetectedFileFormat> _detectFileFormat(File file) async {
  try {
    final header = await file.openRead(0, 1024).fold<List<int>>([], (acc, chunk) {
      acc.addAll(chunk);
      return acc;
    });
    return OfflineCacheService.detectFormat(
      Uint8List.fromList(header),
      filename: file.path,
    );
  } catch (_) {
    return OfflineCacheService.detectFormat(
      Uint8List(0),
      filename: file.path,
    );
  }
}

Future<void> _openWithExternalApp(
  BuildContext context,
  File file,
  String displayName,
  DetectedFileFormat format,
) async {
  final result = await OpenFilex.open(
    file.path,
    type: format.mimeType == 'application/octet-stream' ? null : format.mimeType,
  );
  if (result.type != ResultType.done && context.mounted) {
    await showDialog<void>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Open Document'),
        content: Text(
          'Detected format: ${format.label}\n'
          'Saved offline as "$displayName".\n\n'
          'No external app could open this file automatically (${result.message}). '
          'You can share or open it with another app.',
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('Close')),
          FilledButton.icon(
            onPressed: () {
              Navigator.pop(ctx);
              SharePlus.instance.share(
                ShareParams(files: [XFile(file.path)], text: displayName),
              );
            },
            icon: const Icon(Icons.share),
            label: const Text('Open / Share'),
          ),
        ],
      ),
    );
  }
}

Future<void> openOrShareDocument(
  BuildContext context, {
  required FamilyService service,
  required String apiPath,
  required String filename,
  bool share = false,
}) async {
  showDialog<void>(
    context: context,
    barrierDismissible: false,
    builder: (_) => const Center(child: CircularProgressIndicator()),
  );

  File? file;
  String? error;
  try {
    file = await service.downloadAndCacheFile(apiPath, filename);
  } catch (e) {
    error = e.toString();
  }

  if (!context.mounted) return;
  Navigator.of(context, rootNavigator: true).pop();

  if (file == null) {
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(content: Text(error ?? 'Could not open document')),
    );
    return;
  }

  final displayName = file.path.split('/').last.split('__').last;

  if (share) {
    await SharePlus.instance.share(
      ShareParams(files: [XFile(file.path)], text: displayName),
    );
    return;
  }

  // First understand the actual file format from bytes before choosing how to view it.
  final detectedFormat = await _detectFileFormat(file);
  if (!context.mounted) return;

  if (detectedFormat.isImage || detectedFormat.isPdf) {
    await Navigator.of(context).push<void>(
      MaterialPageRoute<void>(
        fullscreenDialog: true,
        builder: (_) => DocumentViewerScreen(
          file: file!,
          displayName: displayName,
          format: detectedFormat,
        ),
      ),
    );
    return;
  }

  await _openWithExternalApp(context, file, displayName, detectedFormat);
}

class DocumentViewerScreen extends StatefulWidget {
  final File file;
  final String displayName;
  final DetectedFileFormat format;

  const DocumentViewerScreen({
    super.key,
    required this.file,
    required this.displayName,
    required this.format,
  });

  @override
  State<DocumentViewerScreen> createState() => _DocumentViewerScreenState();
}

class _DocumentViewerScreenState extends State<DocumentViewerScreen> {
  final List<Uint8List> _pdfPages = [];
  bool _loadingPdf = false;
  String? _pdfError;

  @override
  void initState() {
    super.initState();
    if (widget.format.isPdf) {
      _loadPdfPages();
    }
  }

  Future<void> _loadPdfPages() async {
    setState(() {
      _loadingPdf = true;
      _pdfError = null;
    });
    try {
      final bytes = await widget.file.readAsBytes();
      await for (final page in Printing.raster(bytes, dpi: 150.0)) {
        if (!mounted) return;
        final pngBytes = await page.toPng();
        if (!mounted) return;
        setState(() {
          _pdfPages.add(pngBytes);
        });
      }
      if (!mounted) return;
      if (_pdfPages.isEmpty) {
        setState(() {
          _pdfError = 'This PDF has no renderable pages or could not be decoded inline.';
        });
      }
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _pdfError = 'Could not render PDF inline ($e).';
      });
    } finally {
      if (mounted) {
        setState(() {
          _loadingPdf = false;
        });
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final isPdf = widget.format.isPdf;
    return Scaffold(
      backgroundColor: isPdf ? Colors.grey.shade900 : Colors.black,
      appBar: AppBar(
        backgroundColor: Colors.black,
        foregroundColor: Colors.white,
        title: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              widget.displayName,
              overflow: TextOverflow.ellipsis,
              style: const TextStyle(fontSize: 16),
            ),
            Text(
              isPdf && _pdfPages.isNotEmpty
                  ? '${widget.format.label} • ${_pdfPages.length} page${_pdfPages.length == 1 ? '' : 's'}'
                  : widget.format.label,
              style: const TextStyle(fontSize: 12, color: Colors.white70),
            ),
          ],
        ),
        actions: [
          IconButton(
            icon: const Icon(Icons.open_in_new),
            tooltip: 'Open in External App',
            onPressed: () => _openWithExternalApp(
              context,
              widget.file,
              widget.displayName,
              widget.format,
            ),
          ),
          IconButton(
            icon: const Icon(Icons.share),
            tooltip: 'Share',
            onPressed: () => SharePlus.instance.share(
              ShareParams(files: [XFile(widget.file.path)], text: widget.displayName),
            ),
          ),
        ],
      ),
      body: isPdf ? _buildPdfBody() : _buildImageBody(),
    );
  }

  Widget _buildImageBody() {
    return Center(
      child: InteractiveViewer(
        minScale: 0.5,
        maxScale: 5.0,
        child: Image.file(
          widget.file,
          fit: BoxFit.contain,
          errorBuilder: (_, __, ___) => _buildFallbackCard(
            'Unable to decode this image (${widget.format.label}).',
          ),
        ),
      ),
    );
  }

  Widget _buildPdfBody() {
    if (_pdfPages.isEmpty && _loadingPdf) {
      return const Center(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            CircularProgressIndicator(color: Colors.white),
            SizedBox(height: 12),
            Text('Rendering PDF pages...', style: TextStyle(color: Colors.white70)),
          ],
        ),
      );
    }

    if (_pdfPages.isEmpty && _pdfError != null) {
      return Center(child: _buildFallbackCard(_pdfError!));
    }

    return Column(
      children: [
        if (_loadingPdf) const LinearProgressIndicator(minHeight: 2),
        Expanded(
          child: InteractiveViewer(
            minScale: 0.8,
            maxScale: 4.5,
            child: ListView.builder(
              padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 16),
              itemCount: _pdfPages.length,
              itemBuilder: (_, index) {
                return Padding(
                  padding: const EdgeInsets.only(bottom: 16),
                  child: Column(
                    children: [
                      Container(
                        decoration: BoxDecoration(
                          color: Colors.white,
                          borderRadius: BorderRadius.circular(6),
                          boxShadow: const [
                            BoxShadow(
                              color: Colors.black45,
                              blurRadius: 8,
                              offset: Offset(0, 2),
                            ),
                          ],
                        ),
                        clipBehavior: Clip.antiAlias,
                        child: Image.memory(
                          _pdfPages[index],
                          fit: BoxFit.contain,
                        ),
                      ),
                      const SizedBox(height: 6),
                      Text(
                        'Page ${index + 1} of ${_pdfPages.length}',
                        style: const TextStyle(color: Colors.white70, fontSize: 12),
                      ),
                    ],
                  ),
                );
              },
            ),
          ),
        ),
      ],
    );
  }

  Widget _buildFallbackCard(String message) {
    return Padding(
      padding: const EdgeInsets.all(24),
      child: Card(
        child: Padding(
          padding: const EdgeInsets.all(20),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              const Icon(Icons.description_outlined, size: 48),
              const SizedBox(height: 12),
              Text(message, textAlign: TextAlign.center),
              const SizedBox(height: 16),
              Wrap(
                spacing: 10,
                runSpacing: 8,
                alignment: WrapAlignment.center,
                children: [
                  FilledButton.icon(
                    onPressed: () => _openWithExternalApp(
                      context,
                      widget.file,
                      widget.displayName,
                      widget.format,
                    ),
                    icon: const Icon(Icons.open_in_new),
                    label: const Text('Open External'),
                  ),
                  OutlinedButton.icon(
                    onPressed: () => SharePlus.instance.share(
                      ShareParams(files: [XFile(widget.file.path)], text: widget.displayName),
                    ),
                    icon: const Icon(Icons.share),
                    label: const Text('Share'),
                  ),
                ],
              ),
            ],
          ),
        ),
      ),
    );
  }
}
