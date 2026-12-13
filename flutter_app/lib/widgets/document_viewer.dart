import 'dart:io';
import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:open_filex/open_filex.dart';
import 'package:share_plus/share_plus.dart';

import '../services/family_service.dart';
import '../services/offline_cache_service.dart';

bool _isImageExtension(String ext) =>
    ext == '.jpg' || ext == '.jpeg' || ext == '.png' || ext == '.webp';

Future<String> _detectFileExt(File file) async {
  try {
    final header = await file.openRead(0, 16).fold<List<int>>([], (acc, chunk) {
      acc.addAll(chunk);
      return acc;
    });
    return OfflineCacheService.detectExtension(
      Uint8List.fromList(header),
      filename: file.path,
    );
  } catch (_) {
    final lower = file.path.toLowerCase();
    final dot = lower.lastIndexOf('.');
    return dot != -1 ? lower.substring(dot) : '.pdf';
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
    await SharePlus.instance.share(ShareParams(files: [XFile(file.path)], text: displayName));
    return;
  }

  final detectedExt = await _detectFileExt(file);
  if (!context.mounted) return;

  if (_isImageExtension(detectedExt)) {
    await showDialog<void>(
      context: context,
      builder: (ctx) => Dialog(
        insetPadding: const EdgeInsets.all(12),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            AppBar(
              title: Text(displayName, overflow: TextOverflow.ellipsis),
              automaticallyImplyLeading: false,
              actions: [
                IconButton(
                  icon: const Icon(Icons.share),
                  onPressed: () => SharePlus.instance.share(ShareParams(files: [XFile(file!.path)])),
                ),
                IconButton(
                  icon: const Icon(Icons.close),
                  onPressed: () => Navigator.pop(ctx),
                ),
              ],
            ),
            Flexible(
              child: InteractiveViewer(
                minScale: 0.5,
                maxScale: 4.0,
                child: Image.file(
                  file!,
                  fit: BoxFit.contain,
                  errorBuilder: (_, __, ___) => const Padding(
                    padding: EdgeInsets.all(24),
                    child: Text('Unable to preview this image.'),
                  ),
                ),
              ),
            ),
          ],
        ),
      ),
    );
    return;
  }

  final mimeType = detectedExt == '.pdf'
      ? 'application/pdf'
      : (detectedExt == '.zip' ? 'application/zip' : null);
  final result = await OpenFilex.open(file.path, type: mimeType);
  if (result.type != ResultType.done && context.mounted) {
    await showDialog<void>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Open Document'),
        content: Text(
          'Saved offline as "$displayName".\n\n'
          'No built-in viewer could open this file automatically (${result.message}). '
          'You can share or open it with another app.',
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('Close')),
          FilledButton.icon(
            onPressed: () {
              Navigator.pop(ctx);
              SharePlus.instance.share(ShareParams(files: [XFile(file!.path)], text: displayName));
            },
            icon: const Icon(Icons.share),
            label: const Text('Open / Share'),
          ),
        ],
      ),
    );
  }
}
