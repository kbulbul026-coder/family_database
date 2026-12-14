import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:share_plus/share_plus.dart';
import 'package:url_launcher/url_launcher.dart';

import '../config/app_config.dart';

Future<void> openGuideVideo(BuildContext context) async {
  final uri = Uri.parse(AppConfig.tutorialVideoUrl);
  var launched = false;
  try {
    launched = await launchUrl(uri, mode: LaunchMode.externalApplication);
  } catch (_) {
    launched = false;
  }

  if (launched || !context.mounted) return;

  await showDialog<void>(
    context: context,
    builder: (ctx) => AlertDialog(
      title: const Text('Watch Guide Video'),
      content: const SelectableText(
        'Open this YouTube link to watch the Hindi app guide:\n\n${AppConfig.tutorialVideoUrl}',
      ),
      actions: [
        TextButton(
          onPressed: () {
            Clipboard.setData(const ClipboardData(text: AppConfig.tutorialVideoUrl));
            Navigator.pop(ctx);
            ScaffoldMessenger.of(context).showSnackBar(
              const SnackBar(content: Text('Video link copied to clipboard.')),
            );
          },
          child: const Text('Copy Link'),
        ),
        FilledButton(
          onPressed: () {
            Navigator.pop(ctx);
            SharePlus.instance.share(
              ShareParams(text: 'Family Digilocker Guide Video: ${AppConfig.tutorialVideoUrl}'),
            );
          },
          child: const Text('Share / Open'),
        ),
      ],
    ),
  );
}
