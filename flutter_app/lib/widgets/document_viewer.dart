import 'dart:io';

import 'package:flutter/material.dart';
import 'package:open_filex/open_filex.dart';
import 'package:share_plus/share_plus.dart';

import '../services/family_service.dart';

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

  if (share) {
    await SharePlus.instance.share(ShareParams(files: [XFile(file.path)], text: filename));
    return;
  }

  final lower = file.path.toLowerCase();
  if (lower.endsWith('.jpg') || lower.endsWith('.jpeg') || lower.endsWith('.png') || lower.endsWith('.webp')) {
    await showDialog<void>(
      context: context,
      builder: (ctx) => Dialog(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            AppBar(
              title: Text(filename, overflow: TextOverflow.ellipsis),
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
            Flexible(child: InteractiveViewer(child: Image.file(file!))),
          ],
        ),
      ),
    );
    return;
  }

  final result = await OpenFilex.open(file.path);
  if (result.type != ResultType.done && context.mounted) {
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(content: Text('Saved offline at ${file.path}. ${result.message}')),
    );
  }
}
