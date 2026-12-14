import 'dart:io';
import 'dart:math' as math;
import 'dart:typed_data';
import 'dart:ui' as ui;

import 'package:flutter/material.dart';
import 'package:path_provider/path_provider.dart';

enum CropHandle {
  topLeft,
  top,
  topRight,
  right,
  bottomRight,
  bottom,
  bottomLeft,
  left,
  move,
}

class CropAspectPreset {
  final String label;
  final double? ratio; // width / height in pixel space; null = free

  const CropAspectPreset(this.label, this.ratio);
}

class CropMath {
  static const double minNormalizedSize = 0.08;

  static const List<CropAspectPreset> presets = [
    CropAspectPreset('Free', null),
    CropAspectPreset('1:1', 1.0),
    CropAspectPreset('ID Card', 1.586),
    CropAspectPreset('A4 Doc', 0.7071),
  ];

  /// Compute the fitted display rect of an image inside [viewportSize].
  static Rect imageDisplayRect(Size viewportSize, int imageWidth, int imageHeight) {
    if (viewportSize.isEmpty || imageWidth <= 0 || imageHeight <= 0) {
      return Rect.zero;
    }
    final fitted = applyBoxFit(
      BoxFit.contain,
      Size(imageWidth.toDouble(), imageHeight.toDouble()),
      viewportSize,
    );
    final dx = (viewportSize.width - fitted.destination.width) / 2;
    final dy = (viewportSize.height - fitted.destination.height) / 2;
    return Offset(dx, dy) & fitted.destination;
  }

  /// Convert normalized [0..1] crop rect to viewport pixel rect.
  static Rect toScreenRect(Rect normalizedCrop, Rect imageRect) {
    return Rect.fromLTRB(
      imageRect.left + normalizedCrop.left * imageRect.width,
      imageRect.top + normalizedCrop.top * imageRect.height,
      imageRect.left + normalizedCrop.right * imageRect.width,
      imageRect.top + normalizedCrop.bottom * imageRect.height,
    );
  }

  /// Convert a normalized crop rect into clamped source pixel coordinates.
  static Rect toPixelRect(Rect normalizedCrop, int imageWidth, int imageHeight) {
    final safe = clampNormalizedRect(normalizedCrop);
    final left = (safe.left * imageWidth).round().clamp(0, math.max(0, imageWidth - 1));
    final top = (safe.top * imageHeight).round().clamp(0, math.max(0, imageHeight - 1));
    final right = (safe.right * imageWidth).round().clamp(left + 1, imageWidth);
    final bottom = (safe.bottom * imageHeight).round().clamp(top + 1, imageHeight);
    return Rect.fromLTRB(
      left.toDouble(),
      top.toDouble(),
      right.toDouble(),
      bottom.toDouble(),
    );
  }

  /// Clamp a normalized rect to stay within [0..1] with minimum dimensions.
  static Rect clampNormalizedRect(Rect rect) {
    var left = rect.left.clamp(0.0, 1.0 - minNormalizedSize);
    var top = rect.top.clamp(0.0, 1.0 - minNormalizedSize);
    var right = rect.right.clamp(left + minNormalizedSize, 1.0);
    var bottom = rect.bottom.clamp(top + minNormalizedSize, 1.0);
    if (right - left < minNormalizedSize) {
      left = (right - minNormalizedSize).clamp(0.0, 1.0 - minNormalizedSize);
      right = left + minNormalizedSize;
    }
    if (bottom - top < minNormalizedSize) {
      top = (bottom - minNormalizedSize).clamp(0.0, 1.0 - minNormalizedSize);
      bottom = top + minNormalizedSize;
    }
    return Rect.fromLTRB(left, top, right, bottom);
  }

  /// Center-fit a normalized crop rect to [pixelAspectRatio] (`pixelW / pixelH`).
  static Rect applyAspectRatio(
    Rect current,
    double? pixelAspectRatio,
    int imageWidth,
    int imageHeight,
  ) {
    if (pixelAspectRatio == null || imageWidth <= 0 || imageHeight <= 0) {
      return clampNormalizedRect(current);
    }
    final normAspect = pixelAspectRatio * imageHeight / imageWidth;
    final center = current.center;
    var w = current.width;
    var h = w / normAspect;
    if (h > 1.0) {
      h = 1.0;
      w = h * normAspect;
    }
    if (w > 1.0) {
      w = 1.0;
      h = w / normAspect;
    }
    if (w < minNormalizedSize) {
      w = minNormalizedSize;
      h = w / normAspect;
    }
    if (h < minNormalizedSize) {
      h = minNormalizedSize;
      w = h * normAspect;
    }
    final halfW = math.min(w, 1.0) / 2;
    final halfH = math.min(h, 1.0) / 2;
    final cx = center.dx.clamp(halfW, 1.0 - halfW);
    final cy = center.dy.clamp(halfH, 1.0 - halfH);
    return Rect.fromCenter(center: Offset(cx, cy), width: halfW * 2, height: halfH * 2);
  }

  /// Determine which crop handle (or move region) is under [position].
  static CropHandle? hitTestHandle(
    Offset position,
    Rect screenCrop, {
    double hitRadius = 26.0,
  }) {
    final corners = <CropHandle, Offset>{
      CropHandle.topLeft: screenCrop.topLeft,
      CropHandle.topRight: screenCrop.topRight,
      CropHandle.bottomRight: screenCrop.bottomRight,
      CropHandle.bottomLeft: screenCrop.bottomLeft,
    };
    CropHandle? bestCorner;
    var bestDist = hitRadius;
    for (final entry in corners.entries) {
      final d = (position - entry.value).distance;
      if (d <= bestDist) {
        bestDist = d;
        bestCorner = entry.key;
      }
    }
    if (bestCorner != null) return bestCorner;

    final edges = <CropHandle, Offset>{
      CropHandle.top: screenCrop.topCenter,
      CropHandle.right: screenCrop.centerRight,
      CropHandle.bottom: screenCrop.bottomCenter,
      CropHandle.left: screenCrop.centerLeft,
    };
    CropHandle? bestEdge;
    bestDist = hitRadius;
    for (final entry in edges.entries) {
      final d = (position - entry.value).distance;
      if (d <= bestDist) {
        bestDist = d;
        bestEdge = entry.key;
      }
    }
    if (bestEdge != null) return bestEdge;

    if (screenCrop.inflate(8.0).contains(position)) {
      return CropHandle.move;
    }
    return null;
  }

  /// Update normalized crop rect for a drag delta in normalized coordinates.
  static Rect dragCropRect({
    required Rect current,
    required CropHandle handle,
    required Offset normalizedDelta,
    double? pixelAspectRatio,
    required int imageWidth,
    required int imageHeight,
  }) {
    if (handle == CropHandle.move) {
      final dx = normalizedDelta.dx.clamp(-current.left, 1.0 - current.right);
      final dy = normalizedDelta.dy.clamp(-current.top, 1.0 - current.bottom);
      return current.shift(Offset(dx, dy));
    }

    var left = current.left;
    var top = current.top;
    var right = current.right;
    var bottom = current.bottom;

    switch (handle) {
      case CropHandle.topLeft:
        left += normalizedDelta.dx;
        top += normalizedDelta.dy;
        break;
      case CropHandle.top:
        top += normalizedDelta.dy;
        break;
      case CropHandle.topRight:
        right += normalizedDelta.dx;
        top += normalizedDelta.dy;
        break;
      case CropHandle.right:
        right += normalizedDelta.dx;
        break;
      case CropHandle.bottomRight:
        right += normalizedDelta.dx;
        bottom += normalizedDelta.dy;
        break;
      case CropHandle.bottom:
        bottom += normalizedDelta.dy;
        break;
      case CropHandle.bottomLeft:
        left += normalizedDelta.dx;
        bottom += normalizedDelta.dy;
        break;
      case CropHandle.left:
        left += normalizedDelta.dx;
        break;
      case CropHandle.move:
        break;
    }

    left = left.clamp(0.0, right - minNormalizedSize);
    top = top.clamp(0.0, bottom - minNormalizedSize);
    right = right.clamp(left + minNormalizedSize, 1.0);
    bottom = bottom.clamp(top + minNormalizedSize, 1.0);

    if (pixelAspectRatio == null || imageWidth <= 0 || imageHeight <= 0) {
      return Rect.fromLTRB(left, top, right, bottom);
    }

    final normAspect = pixelAspectRatio * imageHeight / imageWidth;
    final movesLeft = handle == CropHandle.topLeft || handle == CropHandle.left || handle == CropHandle.bottomLeft;
    final movesTop = handle == CropHandle.topLeft || handle == CropHandle.top || handle == CropHandle.topRight;

    var w = right - left;
    var h = bottom - top;

    if (handle == CropHandle.top || handle == CropHandle.bottom) {
      w = h * normAspect;
      final cx = (left + right) / 2;
      if (cx - w / 2 < 0) {
        w = cx * 2;
        h = w / normAspect;
      }
      if (cx + w / 2 > 1.0) {
        w = (1.0 - cx) * 2;
        h = w / normAspect;
      }
      left = (cx - w / 2).clamp(0.0, 1.0 - minNormalizedSize);
      right = (cx + w / 2).clamp(left + minNormalizedSize, 1.0);
      if (movesTop) {
        top = (bottom - h).clamp(0.0, bottom - minNormalizedSize);
      } else {
        bottom = (top + h).clamp(top + minNormalizedSize, 1.0);
      }
      return Rect.fromLTRB(left, top, right, bottom);
    }

    if (handle == CropHandle.left || handle == CropHandle.right) {
      h = w / normAspect;
      final cy = (top + bottom) / 2;
      if (cy - h / 2 < 0) {
        h = cy * 2;
        w = h * normAspect;
      }
      if (cy + h / 2 > 1.0) {
        h = (1.0 - cy) * 2;
        w = h * normAspect;
      }
      top = (cy - h / 2).clamp(0.0, 1.0 - minNormalizedSize);
      bottom = (cy + h / 2).clamp(top + minNormalizedSize, 1.0);
      if (movesLeft) {
        left = (right - w).clamp(0.0, right - minNormalizedSize);
      } else {
        right = (left + w).clamp(left + minNormalizedSize, 1.0);
      }
      return Rect.fromLTRB(left, top, right, bottom);
    }

    // Corner handles with fixed aspect ratio
    h = w / normAspect;
    final maxW = movesLeft ? right : 1.0 - left;
    final maxH = movesTop ? bottom : 1.0 - top;
    if (h > maxH) {
      h = maxH;
      w = h * normAspect;
    }
    if (w > maxW) {
      w = maxW;
      h = w / normAspect;
    }
    if (w < minNormalizedSize) {
      w = minNormalizedSize;
      h = w / normAspect;
    }
    if (h < minNormalizedSize) {
      h = minNormalizedSize;
      w = h * normAspect;
    }
    if (movesLeft) {
      left = (right - w).clamp(0.0, right - minNormalizedSize);
    } else {
      right = (left + w).clamp(left + minNormalizedSize, 1.0);
    }
    if (movesTop) {
      top = (bottom - h).clamp(0.0, bottom - minNormalizedSize);
    } else {
      bottom = (top + h).clamp(top + minNormalizedSize, 1.0);
    }
    return Rect.fromLTRB(left, top, right, bottom);
  }
}

/// Interactive pure-Flutter manual crop and 90-degree rotate editor.
///
/// Returns the cropped [File], the original [imageFile] if the user selects
/// "Use Original", or `null` if cancelled.
Future<File?> showManualImageCropper(
  BuildContext context, {
  required File imageFile,
  bool squareByDefault = false,
}) {
  return Navigator.of(context).push<File?>(
    MaterialPageRoute<File?>(
      fullscreenDialog: true,
      builder: (_) => ManualImageCropScreen(
        imageFile: imageFile,
        squareByDefault: squareByDefault,
      ),
    ),
  );
}

class ManualImageCropScreen extends StatefulWidget {
  final File imageFile;
  final bool squareByDefault;

  const ManualImageCropScreen({
    super.key,
    required this.imageFile,
    this.squareByDefault = false,
  });

  @override
  State<ManualImageCropScreen> createState() => _ManualImageCropScreenState();
}

class _ManualImageCropScreenState extends State<ManualImageCropScreen> {
  ui.Image? _workingImage;
  String? _loadError;
  bool _saving = false;
  Rect _cropRect = const Rect.fromLTRB(0.05, 0.05, 0.95, 0.95);
  double? _aspectRatio;
  CropHandle? _activeHandle;

  @override
  void initState() {
    super.initState();
    _aspectRatio = widget.squareByDefault ? 1.0 : null;
    _loadImage();
  }

  @override
  void dispose() {
    _workingImage?.dispose();
    super.dispose();
  }

  Future<void> _loadImage() async {
    try {
      final bytes = await widget.imageFile.readAsBytes();
      final codec = await ui.instantiateImageCodec(bytes);
      final frame = await codec.getNextFrame();
      codec.dispose();
      final img = frame.image;
      if (!mounted) {
        img.dispose();
        return;
      }
      setState(() {
        _workingImage = img;
        _cropRect = _aspectRatio != null
            ? CropMath.applyAspectRatio(
                const Rect.fromLTRB(0.05, 0.05, 0.95, 0.95),
                _aspectRatio,
                img.width,
                img.height,
              )
            : const Rect.fromLTRB(0.04, 0.04, 0.96, 0.96);
      });
    } catch (e) {
      if (!mounted) return;
      setState(() => _loadError = 'Could not load image for cropping: $e');
    }
  }

  Future<void> _rotate({required bool clockwise}) async {
    final src = _workingImage;
    if (src == null || _saving) return;

    final newW = src.height;
    final newH = src.width;
    final recorder = ui.PictureRecorder();
    final canvas = Canvas(recorder);
    if (clockwise) {
      canvas.translate(newW.toDouble(), 0);
      canvas.rotate(math.pi / 2);
    } else {
      canvas.translate(0, newH.toDouble());
      canvas.rotate(-math.pi / 2);
    }
    canvas.drawImage(src, Offset.zero, Paint()..filterQuality = FilterQuality.high);
    final picture = recorder.endRecording();
    final rotated = await picture.toImage(newW, newH);
    picture.dispose();

    if (!mounted) {
      rotated.dispose();
      return;
    }

    final old = _workingImage;
    setState(() {
      _workingImage = rotated;
      _cropRect = _aspectRatio != null
          ? CropMath.applyAspectRatio(
              const Rect.fromLTRB(0.04, 0.04, 0.96, 0.96),
              _aspectRatio,
              rotated.width,
              rotated.height,
            )
          : const Rect.fromLTRB(0.04, 0.04, 0.96, 0.96);
    });
    old?.dispose();
  }

  void _selectAspect(double? ratio) {
    final img = _workingImage;
    if (img == null) return;
    setState(() {
      _aspectRatio = ratio;
      _cropRect = CropMath.applyAspectRatio(_cropRect, ratio, img.width, img.height);
    });
  }

  void _resetCrop() {
    final img = _workingImage;
    if (img == null) return;
    setState(() {
      _cropRect = _aspectRatio != null
          ? CropMath.applyAspectRatio(
              const Rect.fromLTRB(0.0, 0.0, 1.0, 1.0),
              _aspectRatio,
              img.width,
              img.height,
            )
          : const Rect.fromLTRB(0.0, 0.0, 1.0, 1.0);
    });
  }

  Future<Uint8List?> _renderCroppedPng(ui.Image src, Rect pixelRect, int maxDimension) async {
    final srcW = pixelRect.width;
    final srcH = pixelRect.height;
    final maxSide = math.max(srcW, srcH);
    final scale = maxSide > maxDimension ? maxDimension / maxSide : 1.0;
    final outW = math.max(1, (srcW * scale).round());
    final outH = math.max(1, (srcH * scale).round());

    final recorder = ui.PictureRecorder();
    final canvas = Canvas(recorder);
    canvas.drawImageRect(
      src,
      pixelRect,
      Rect.fromLTWH(0, 0, outW.toDouble(), outH.toDouble()),
      Paint()..filterQuality = FilterQuality.high,
    );
    final picture = recorder.endRecording();
    final croppedImg = await picture.toImage(outW, outH);
    picture.dispose();
    final byteData = await croppedImg.toByteData(format: ui.ImageByteFormat.png);
    croppedImg.dispose();
    return byteData?.buffer.asUint8List();
  }

  Future<void> _applyCrop() async {
    final src = _workingImage;
    if (src == null || _saving) return;

    setState(() => _saving = true);
    try {
      final pixelRect = CropMath.toPixelRect(_cropRect, src.width, src.height);
      var pngBytes = await _renderCroppedPng(src, pixelRect, 2048);
      if (pngBytes != null && pngBytes.lengthInBytes > 4500000) {
        pngBytes = await _renderCroppedPng(src, pixelRect, 1400);
      }
      if (pngBytes == null) {
        throw Exception('Failed to encode cropped image.');
      }

      final tempDir = await getTemporaryDirectory();
      final outFile = File('${tempDir.path}/cropped_${DateTime.now().millisecondsSinceEpoch}.png');
      await outFile.writeAsBytes(pngBytes, flush: true);

      if (mounted) {
        Navigator.of(context).pop(outFile);
      }
    } catch (e) {
      if (!mounted) return;
      setState(() => _saving = false);
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Crop failed: $e')),
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: Colors.black,
      appBar: AppBar(
        backgroundColor: Colors.black,
        foregroundColor: Colors.white,
        title: const Text('Crop & Rotate'),
        actions: [
          TextButton(
            onPressed: _saving ? null : () => Navigator.of(context).pop(widget.imageFile),
            child: const Text('Use Original', style: TextStyle(color: Colors.white70)),
          ),
          const SizedBox(width: 4),
          FilledButton.icon(
            onPressed: (_workingImage == null || _saving) ? null : _applyCrop,
            icon: _saving
                ? const SizedBox(
                    width: 16,
                    height: 16,
                    child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white),
                  )
                : const Icon(Icons.check),
            label: const Text('Apply'),
          ),
          const SizedBox(width: 8),
        ],
      ),
      body: Column(
        children: [
          Expanded(
            child: _loadError != null
                ? Center(
                    child: Padding(
                      padding: const EdgeInsets.all(24),
                      child: Text(
                        _loadError!,
                        style: const TextStyle(color: Colors.white70),
                        textAlign: TextAlign.center,
                      ),
                    ),
                  )
                : _workingImage == null
                    ? const Center(child: CircularProgressIndicator(color: Colors.white))
                    : Padding(
                        padding: const EdgeInsets.all(16),
                        child: LayoutBuilder(
                          builder: (context, constraints) {
                            final img = _workingImage!;
                            final viewport = constraints.biggest;
                            final imgRect = CropMath.imageDisplayRect(viewport, img.width, img.height);
                            final screenCrop = CropMath.toScreenRect(_cropRect, imgRect);

                            return GestureDetector(
                              behavior: HitTestBehavior.opaque,
                              onPanStart: (details) {
                                _activeHandle = CropMath.hitTestHandle(details.localPosition, screenCrop);
                              },
                              onPanUpdate: (details) {
                                final handle = _activeHandle;
                                if (handle == null || imgRect.width <= 0 || imgRect.height <= 0) return;
                                final normDelta = Offset(
                                  details.delta.dx / imgRect.width,
                                  details.delta.dy / imgRect.height,
                                );
                                setState(() {
                                  _cropRect = CropMath.dragCropRect(
                                    current: _cropRect,
                                    handle: handle,
                                    normalizedDelta: normDelta,
                                    pixelAspectRatio: _aspectRatio,
                                    imageWidth: img.width,
                                    imageHeight: img.height,
                                  );
                                });
                              },
                              onPanEnd: (_) => _activeHandle = null,
                              onPanCancel: () => _activeHandle = null,
                              child: Stack(
                                children: [
                                  Positioned.fromRect(
                                    rect: imgRect,
                                    child: RawImage(
                                      image: img,
                                      fit: BoxFit.fill,
                                    ),
                                  ),
                                  Positioned.fill(
                                    child: IgnorePointer(
                                      child: CustomPaint(
                                        painter: _CropOverlayPainter(
                                          imageRect: imgRect,
                                          cropRect: screenCrop,
                                        ),
                                      ),
                                    ),
                                  ),
                                ],
                              ),
                            );
                          },
                        ),
                      ),
          ),
          Container(
            color: Colors.grey.shade900,
            padding: const EdgeInsets.fromLTRB(12, 8, 12, 12),
            child: SafeArea(
              top: false,
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  SingleChildScrollView(
                    scrollDirection: Axis.horizontal,
                    child: Row(
                      children: CropMath.presets.map((preset) {
                        final selected = _aspectRatio == preset.ratio;
                        return Padding(
                          padding: const EdgeInsets.only(right: 8),
                          child: ChoiceChip(
                            label: Text(preset.label),
                            selected: selected,
                            onSelected: _saving ? null : (_) => _selectAspect(preset.ratio),
                          ),
                        );
                      }).toList(),
                    ),
                  ),
                  const SizedBox(height: 6),
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceEvenly,
                    children: [
                      TextButton.icon(
                        onPressed: (_workingImage == null || _saving)
                            ? null
                            : () => _rotate(clockwise: false),
                        icon: const Icon(Icons.rotate_left, color: Colors.white),
                        label: const Text('Rotate Left', style: TextStyle(color: Colors.white)),
                      ),
                      TextButton.icon(
                        onPressed: (_workingImage == null || _saving) ? null : _resetCrop,
                        icon: const Icon(Icons.crop_free, color: Colors.white70),
                        label: const Text('Full', style: TextStyle(color: Colors.white70)),
                      ),
                      TextButton.icon(
                        onPressed: (_workingImage == null || _saving)
                            ? null
                            : () => _rotate(clockwise: true),
                        icon: const Icon(Icons.rotate_right, color: Colors.white),
                        label: const Text('Rotate Right', style: TextStyle(color: Colors.white)),
                      ),
                    ],
                  ),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }
}

class _CropOverlayPainter extends CustomPainter {
  final Rect imageRect;
  final Rect cropRect;

  const _CropOverlayPainter({
    required this.imageRect,
    required this.cropRect,
  });

  @override
  void paint(Canvas canvas, Size size) {
    final dimPath = Path.combine(
      PathOperation.difference,
      Path()..addRect(imageRect),
      Path()..addRect(cropRect),
    );
    canvas.drawPath(dimPath, Paint()..color = const Color(0x94000000));

    final borderPaint = Paint()
      ..color = Colors.white
      ..style = PaintingStyle.stroke
      ..strokeWidth = 1.6;
    canvas.drawRect(cropRect, borderPaint);

    final gridPaint = Paint()
      ..color = const Color(0x59FFFFFF)
      ..style = PaintingStyle.stroke
      ..strokeWidth = 0.8;
    for (var i = 1; i <= 2; i++) {
      final dx = cropRect.left + cropRect.width * i / 3;
      final dy = cropRect.top + cropRect.height * i / 3;
      canvas.drawLine(Offset(dx, cropRect.top), Offset(dx, cropRect.bottom), gridPaint);
      canvas.drawLine(Offset(cropRect.left, dy), Offset(cropRect.right, dy), gridPaint);
    }

    final handlePaint = Paint()
      ..color = Colors.tealAccent
      ..style = PaintingStyle.stroke
      ..strokeWidth = 3.5
      ..strokeCap = StrokeCap.round;

    const arm = 18.0;
    // Top-left
    canvas.drawLine(cropRect.topLeft, cropRect.topLeft + const Offset(arm, 0), handlePaint);
    canvas.drawLine(cropRect.topLeft, cropRect.topLeft + const Offset(0, arm), handlePaint);
    // Top-right
    canvas.drawLine(cropRect.topRight, cropRect.topRight + const Offset(-arm, 0), handlePaint);
    canvas.drawLine(cropRect.topRight, cropRect.topRight + const Offset(0, arm), handlePaint);
    // Bottom-left
    canvas.drawLine(cropRect.bottomLeft, cropRect.bottomLeft + const Offset(arm, 0), handlePaint);
    canvas.drawLine(cropRect.bottomLeft, cropRect.bottomLeft + const Offset(0, -arm), handlePaint);
    // Bottom-right
    canvas.drawLine(cropRect.bottomRight, cropRect.bottomRight + const Offset(-arm, 0), handlePaint);
    canvas.drawLine(cropRect.bottomRight, cropRect.bottomRight + const Offset(0, -arm), handlePaint);
  }

  @override
  bool shouldRepaint(covariant _CropOverlayPainter oldDelegate) {
    return oldDelegate.imageRect != imageRect || oldDelegate.cropRect != cropRect;
  }
}
