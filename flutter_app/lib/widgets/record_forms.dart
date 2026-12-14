import 'dart:io';

import 'package:file_picker/file_picker.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:google_mlkit_document_scanner/google_mlkit_document_scanner.dart';
import 'package:image_picker/image_picker.dart';

import '../models/family_models.dart';
import '../services/family_service.dart';
import 'manual_crop_screen.dart';

bool _isImageFilePath(String path) {
  final lower = path.toLowerCase();
  return lower.endsWith('.jpg') ||
      lower.endsWith('.jpeg') ||
      lower.endsWith('.png') ||
      lower.endsWith('.webp');
}

File _fileFromUriOrPath(String uriOrPath) {
  final path = uriOrPath.startsWith('file://')
      ? Uri.parse(uriOrPath).toFilePath()
      : uriOrPath;
  return File(path);
}

Future<File?> _scanDocumentWithMlKit(
  BuildContext context, {
  required bool asPdf,
}) async {
  final scanner = DocumentScanner(
    options: DocumentScannerOptions(
      documentFormats: asPdf ? const {DocumentFormat.pdf} : const {DocumentFormat.jpeg},
      pageLimit: asPdf ? 5 : 1,
      mode: ScannerMode.full,
      isGalleryImport: true,
    ),
  );
  try {
    final result = await scanner.scanDocument();
    if (asPdf) {
      final uri = result.pdf?.uri;
      if (uri != null && uri.isNotEmpty) {
        return _fileFromUriOrPath(uri);
      }
      return null;
    }
    final images = result.images;
    if (images != null && images.isNotEmpty) {
      return _fileFromUriOrPath(images.first);
    }
    return null;
  } on PlatformException catch (e) {
    if (context.mounted) {
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Document scanner unavailable: ${e.message ?? e.code}')),
      );
    }
    return null;
  } catch (_) {
    return null;
  } finally {
    try {
      await scanner.close();
    } catch (_) {}
  }
}

Future<File?> _pickDocumentOrImage(BuildContext context, {bool imagesOnly = false}) async {
  final source = await showModalBottomSheet<String>(
    context: context,
    builder: (ctx) => SafeArea(
      child: Wrap(
        children: [
          if (!imagesOnly) ...[
            ListTile(
              leading: const Icon(Icons.document_scanner, color: Colors.teal),
              title: const Text('Scan Document (Auto-Crop & Enhance)'),
              subtitle: const Text('Photo / JPG with shadow cleanup & gallery import'),
              onTap: () => Navigator.pop(ctx, 'scan_jpg'),
            ),
            ListTile(
              leading: const Icon(Icons.picture_as_pdf, color: Colors.teal),
              title: const Text('Scan as PDF (Multi-Page Auto-Crop)'),
              subtitle: const Text('Combine up to 5 enhanced pages into one PDF'),
              onTap: () => Navigator.pop(ctx, 'scan_pdf'),
            ),
          ],
          ListTile(
            leading: const Icon(Icons.camera_alt),
            title: const Text('Take Photo & Manual Crop (Camera)'),
            subtitle: const Text('Capture raw photo then crop & rotate manually'),
            onTap: () => Navigator.pop(ctx, 'camera'),
          ),
          ListTile(
            leading: const Icon(Icons.photo_library),
            title: const Text('Choose Image & Manual Crop (Gallery)'),
            subtitle: const Text('Pick a photo then crop & rotate manually'),
            onTap: () => Navigator.pop(ctx, 'gallery'),
          ),
          if (!imagesOnly)
            ListTile(
              leading: const Icon(Icons.attach_file),
              title: const Text('Choose PDF / Document File'),
              onTap: () => Navigator.pop(ctx, 'file'),
            ),
        ],
      ),
    ),
  );

  if (source == null) return null;
  if (source == 'scan_jpg' || source == 'scan_pdf') {
    if (!context.mounted) return null;
    return _scanDocumentWithMlKit(context, asPdf: source == 'scan_pdf');
  }
  if (source == 'camera' || source == 'gallery') {
    final picked = await ImagePicker().pickImage(
      source: source == 'camera' ? ImageSource.camera : ImageSource.gallery,
      imageQuality: 85,
    );
    if (picked == null) return null;
    final pickedFile = File(picked.path);
    if (!context.mounted) return pickedFile;
    return showManualImageCropper(
      context,
      imageFile: pickedFile,
      squareByDefault: imagesOnly,
    );
  }
  final pickedFile = await FilePicker.pickFile(
    type: FileType.custom,
    allowedExtensions: const ['pdf', 'jpg', 'jpeg', 'png', 'webp'],
  );
  final path = pickedFile?.path;
  if (path == null) return null;
  final selectedFile = File(path);
  if (_isImageFilePath(path) && context.mounted) {
    return showManualImageCropper(
      context,
      imageFile: selectedFile,
      squareByDefault: imagesOnly,
    );
  }
  return selectedFile;
}

Future<String?> _pickDateString(BuildContext context, String initial) async {
  final parsed = DateTime.tryParse(initial) ?? DateTime.now();
  final picked = await showDatePicker(
    context: context,
    initialDate: parsed,
    firstDate: DateTime(1920),
    lastDate: DateTime(2100),
  );
  if (picked == null) return null;
  final m = picked.month.toString().padLeft(2, '0');
  final d = picked.day.toString().padLeft(2, '0');
  return '${picked.year}-$m-$d';
}

Widget _dropdownField({
  required String label,
  required String? value,
  required List<ChoiceOption> options,
  required ValueChanged<String?> onChanged,
}) {
  final validValues = options.map((o) => o.value).toSet();
  final selected = validValues.contains(value) ? value : (options.isNotEmpty ? options.first.value : null);
  return DropdownButtonFormField<String>(
    value: selected,
    isExpanded: true,
    decoration: InputDecoration(labelText: label, border: const OutlineInputBorder()),
    items: options
        .map((o) => DropdownMenuItem<String>(
              value: o.value,
              child: Text(o.label, overflow: TextOverflow.ellipsis),
            ))
        .toList(),
    onChanged: onChanged,
  );
}

Widget _dateField(BuildContext context, String label, TextEditingController ctrl) {
  return TextFormField(
    controller: ctrl,
    readOnly: true,
    decoration: InputDecoration(
      labelText: label,
      border: const OutlineInputBorder(),
      suffixIcon: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          if (ctrl.text.isNotEmpty)
            IconButton(
              icon: const Icon(Icons.clear, size: 18),
              onPressed: () => ctrl.clear(),
            ),
          IconButton(
            icon: const Icon(Icons.calendar_today, size: 18),
            onPressed: () async {
              final d = await _pickDateString(context, ctrl.text);
              if (d != null) ctrl.text = d;
            },
          ),
        ],
      ),
    ),
    onTap: () async {
      final d = await _pickDateString(context, ctrl.text);
      if (d != null) ctrl.text = d;
    },
  );
}

Widget _fileTile(BuildContext context, String label, File? file, ValueChanged<File?> onPicked, {bool imagesOnly = false}) {
  final canCrop = file != null && _isImageFilePath(file.path);
  return ListTile(
    contentPadding: EdgeInsets.zero,
    leading: Icon(file != null ? Icons.check_circle : Icons.attach_file, color: file != null ? Colors.green : null),
    title: Text(file != null ? '$label: ${file.path.split('/').last}' : 'Attach $label (optional)'),
    trailing: Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        if (canCrop)
          IconButton(
            tooltip: 'Crop manually',
            icon: const Icon(Icons.crop),
            onPressed: () async {
              final cropped = await showManualImageCropper(
                context,
                imageFile: file,
                squareByDefault: imagesOnly,
              );
              if (context.mounted && cropped != null) onPicked(cropped);
            },
          ),
        TextButton(
          onPressed: () async {
            final f = await _pickDocumentOrImage(context, imagesOnly: imagesOnly);
            if (context.mounted && f != null) onPicked(f);
          },
          child: Text(file != null ? 'Change' : 'Choose'),
        ),
      ],
    ),
  );
}

Future<bool> showPersonFormSheet(
  BuildContext context, {
  required FamilyService service,
  required AppChoices choices,
  PersonModel? existing,
  bool isOwnProfile = false,
}) async {
  final nameCtrl = TextEditingController(text: existing?.name ?? '');
  final phoneCtrl = TextEditingController(text: existing?.phone ?? '');
  final dobCtrl = TextEditingController(text: existing?.dob ?? '');
  final fatherCtrl = TextEditingController(text: existing?.fatherDisplay ?? '');
  final motherCtrl = TextEditingController(text: existing?.motherDisplay ?? '');
  var vaccine = existing?.vaccine.isNotEmpty == true ? existing!.vaccine : 'unknown';
  File? photo;
  var saving = false;
  String? error;

  final saved = await showModalBottomSheet<bool>(
    context: context,
    isScrollControlled: true,
    builder: (ctx) => StatefulBuilder(
      builder: (ctx, setState) => Padding(
        padding: EdgeInsets.only(
          left: 16,
          right: 16,
          top: 16,
          bottom: MediaQuery.of(ctx).viewInsets.bottom + 16,
        ),
        child: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Text(
                existing == null ? 'Add Family Member' : (isOwnProfile ? 'Edit My Profile' : 'Edit Family Member'),
                style: Theme.of(ctx).textTheme.titleLarge,
              ),
              const SizedBox(height: 12),
              TextField(controller: nameCtrl, decoration: const InputDecoration(labelText: 'Full Name *', border: OutlineInputBorder())),
              const SizedBox(height: 10),
              TextField(controller: phoneCtrl, keyboardType: TextInputType.phone, decoration: const InputDecoration(labelText: 'Phone Number', border: OutlineInputBorder())),
              const SizedBox(height: 10),
              _dateField(ctx, 'Date of Birth (YYYY-MM-DD)', dobCtrl),
              const SizedBox(height: 10),
              TextField(controller: fatherCtrl, decoration: const InputDecoration(labelText: "Father's Name", border: OutlineInputBorder())),
              const SizedBox(height: 10),
              TextField(controller: motherCtrl, decoration: const InputDecoration(labelText: "Mother's Name", border: OutlineInputBorder())),
              const SizedBox(height: 10),
              _dropdownField(
                label: 'COVID-19 Vaccination',
                value: vaccine,
                options: choices.vaccineChoices,
                onChanged: (v) => setState(() => vaccine = v ?? 'unknown'),
              ),
              const SizedBox(height: 6),
              _fileTile(ctx, 'Profile Photo', photo, (f) => setState(() => photo = f), imagesOnly: true),
              if (error != null) ...[
                const SizedBox(height: 6),
                Text(error!, style: const TextStyle(color: Colors.red)),
              ],
              const SizedBox(height: 12),
              FilledButton(
                onPressed: saving
                    ? null
                    : () async {
                        if (nameCtrl.text.trim().isEmpty) {
                          setState(() => error = 'Full Name is required.');
                          return;
                        }
                        setState(() {
                          saving = true;
                          error = null;
                        });
                        try {
                          final fields = <String, String>{
                            'name': nameCtrl.text.trim(),
                            'phone': phoneCtrl.text.trim(),
                            'father_name': fatherCtrl.text.trim(),
                            'mother_name': motherCtrl.text.trim(),
                            'vaccine': vaccine,
                          };
                          if (dobCtrl.text.trim().isNotEmpty) {
                            fields['dob'] = dobCtrl.text.trim();
                          }
                          if (isOwnProfile) {
                            await service.updateProfile(fields: fields, imageFile: photo);
                          } else {
                            await service.saveFamilyMember(personId: existing?.id, fields: fields, imageFile: photo);
                          }
                          if (ctx.mounted) Navigator.pop(ctx, true);
                        } catch (e) {
                          setState(() {
                            error = e.toString();
                            saving = false;
                          });
                        }
                      },
                child: saving ? const SizedBox(height: 20, width: 20, child: CircularProgressIndicator(strokeWidth: 2)) : const Text('Save'),
              ),
            ],
          ),
        ),
      ),
    ),
  );
  return saved == true;
}

Future<bool> showIdentyFormSheet(
  BuildContext context, {
  required FamilyService service,
  required AppChoices choices,
  required int personId,
  IdentyItem? existing,
}) async {
  var idType = existing?.idType.isNotEmpty == true ? existing!.idType : (choices.idTypes.isNotEmpty ? choices.idTypes.first.value : 'uida');
  final certCtrl = TextEditingController(text: existing?.certNo ?? '');
  final expCtrl = TextEditingController(text: existing?.expiryDate ?? '');
  final remarkCtrl = TextEditingController(text: existing?.remark ?? '');
  File? docFile;
  var saving = false;
  String? error;

  final saved = await showModalBottomSheet<bool>(
    context: context,
    isScrollControlled: true,
    builder: (ctx) => StatefulBuilder(
      builder: (ctx, setState) => Padding(
        padding: EdgeInsets.only(left: 16, right: 16, top: 16, bottom: MediaQuery.of(ctx).viewInsets.bottom + 16),
        child: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Text(existing == null ? 'Add Identity Card' : 'Update Identity Card', style: Theme.of(ctx).textTheme.titleLarge),
              const SizedBox(height: 12),
              _dropdownField(
                label: 'ID Type',
                value: idType,
                options: choices.idTypes,
                onChanged: (v) => setState(() => idType = v ?? idType),
              ),
              const SizedBox(height: 10),
              TextField(controller: certCtrl, decoration: const InputDecoration(labelText: 'ID Number *', border: OutlineInputBorder())),
              const SizedBox(height: 10),
              _dateField(ctx, 'Expiry Date (optional)', expCtrl),
              const SizedBox(height: 10),
              TextField(controller: remarkCtrl, decoration: const InputDecoration(labelText: 'Remark / Notes', border: OutlineInputBorder())),
              const SizedBox(height: 6),
              _fileTile(ctx, 'ID Document (PDF/Image)', docFile, (f) => setState(() => docFile = f)),
              if (error != null) Text(error!, style: const TextStyle(color: Colors.red)),
              const SizedBox(height: 12),
              FilledButton(
                onPressed: saving
                    ? null
                    : () async {
                        setState(() {
                          saving = true;
                          error = null;
                        });
                        try {
                          final fields = <String, String>{
                            'person': personId.toString(),
                            'id_type': idType,
                            'cert_no': certCtrl.text.trim(),
                            'remark': remarkCtrl.text.trim(),
                          };
                          if (expCtrl.text.trim().isNotEmpty) {
                            fields['expiry_date'] = expCtrl.text.trim();
                          }
                          await service.saveChildRecord(
                            resource: 'identies',
                            recordId: existing?.id,
                            fields: fields,
                            files: docFile != null ? {'idcard': docFile!} : const {},
                          );
                          if (ctx.mounted) Navigator.pop(ctx, true);
                        } catch (e) {
                          setState(() {
                            error = e.toString();
                            saving = false;
                          });
                        }
                      },
                child: saving ? const SizedBox(height: 20, width: 20, child: CircularProgressIndicator(strokeWidth: 2)) : const Text('Save ID'),
              ),
            ],
          ),
        ),
      ),
    ),
  );
  return saved == true;
}

Future<bool> showJharsewaFormSheet(
  BuildContext context, {
  required FamilyService service,
  required AppChoices choices,
  required int personId,
  JharsewaItem? existing,
}) async {
  var certType = existing?.type.isNotEmpty == true ? existing!.type : (choices.jharsewaTypes.isNotEmpty ? choices.jharsewaTypes.first.value : 'resident');
  final certCtrl = TextEditingController(text: existing?.certNo ?? '');
  final tokenCtrl = TextEditingController(text: existing?.tokenNo ?? '');
  final issueCtrl = TextEditingController(text: existing?.dateOfIssue ?? '');
  final expCtrl = TextEditingController(text: existing?.expiryDate ?? '');
  File? docFile;
  var saving = false;
  String? error;

  final saved = await showModalBottomSheet<bool>(
    context: context,
    isScrollControlled: true,
    builder: (ctx) => StatefulBuilder(
      builder: (ctx, setState) => Padding(
        padding: EdgeInsets.only(left: 16, right: 16, top: 16, bottom: MediaQuery.of(ctx).viewInsets.bottom + 16),
        child: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Text(existing == null ? 'Add State Certificate' : 'Update State Certificate', style: Theme.of(ctx).textTheme.titleLarge),
              const SizedBox(height: 12),
              _dropdownField(
                label: 'Certificate Type',
                value: certType,
                options: choices.jharsewaTypes,
                onChanged: (v) => setState(() => certType = v ?? certType),
              ),
              const SizedBox(height: 10),
              TextField(controller: certCtrl, decoration: const InputDecoration(labelText: 'Certificate Number *', border: OutlineInputBorder())),
              const SizedBox(height: 10),
              TextField(controller: tokenCtrl, decoration: const InputDecoration(labelText: 'Token Number *', border: OutlineInputBorder())),
              const SizedBox(height: 10),
              _dateField(ctx, 'Date of Issue * (YYYY-MM-DD)', issueCtrl),
              const SizedBox(height: 10),
              _dateField(ctx, 'Expiry Date (optional)', expCtrl),
              const SizedBox(height: 6),
              _fileTile(ctx, 'Certificate File', docFile, (f) => setState(() => docFile = f)),
              if (error != null) Text(error!, style: const TextStyle(color: Colors.red)),
              const SizedBox(height: 12),
              FilledButton(
                onPressed: saving
                    ? null
                    : () async {
                        setState(() {
                          saving = true;
                          error = null;
                        });
                        try {
                          final fields = <String, String>{
                            'person': personId.toString(),
                            'type': certType,
                            'cert_no': certCtrl.text.trim(),
                            'token_no': tokenCtrl.text.trim(),
                            'date_of_issue': issueCtrl.text.trim(),
                          };
                          if (expCtrl.text.trim().isNotEmpty) {
                            fields['expiry_date'] = expCtrl.text.trim();
                          }
                          await service.saveChildRecord(
                            resource: 'jharsewa',
                            recordId: existing?.id,
                            fields: fields,
                            files: docFile != null ? {'document': docFile!} : const {},
                          );
                          if (ctx.mounted) Navigator.pop(ctx, true);
                        } catch (e) {
                          setState(() {
                            error = e.toString();
                            saving = false;
                          });
                        }
                      },
                child: saving ? const SizedBox(height: 20, width: 20, child: CircularProgressIndicator(strokeWidth: 2)) : const Text('Save Certificate'),
              ),
            ],
          ),
        ),
      ),
    ),
  );
  return saved == true;
}

Future<bool> showEducationFormSheet(
  BuildContext context, {
  required FamilyService service,
  required AppChoices choices,
  required int personId,
  EducationItem? existing,
}) async {
  var exam = existing?.examPassed.isNotEmpty == true ? existing!.examPassed : (choices.exams.isNotEmpty ? choices.exams.first.value : '10');
  var board = existing?.board.isNotEmpty == true ? existing!.board : (choices.boards.isNotEmpty ? choices.boards.first.value : 'cbse');
  var scoreType = existing?.cgpaPerc.isNotEmpty == true ? existing!.cgpaPerc : 'percentage';
  final dateCtrl = TextEditingController(text: existing?.yearOfPass ?? '');
  final rollCtrl = TextEditingController(text: existing?.rollNo ?? '');
  final scoreCtrl = TextEditingController(text: existing?.scored ?? '');
  File? admitFile;
  File? marksheetFile;
  File? passingFile;
  var saving = false;
  String? error;

  final saved = await showModalBottomSheet<bool>(
    context: context,
    isScrollControlled: true,
    builder: (ctx) => StatefulBuilder(
      builder: (ctx, setState) => Padding(
        padding: EdgeInsets.only(left: 16, right: 16, top: 16, bottom: MediaQuery.of(ctx).viewInsets.bottom + 16),
        child: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Text(existing == null ? 'Add Education Record' : 'Update Education Record', style: Theme.of(ctx).textTheme.titleLarge),
              const SizedBox(height: 12),
              _dropdownField(label: 'Exam / Class', value: exam, options: choices.exams, onChanged: (v) => setState(() => exam = v ?? exam)),
              const SizedBox(height: 10),
              _dropdownField(label: 'Board / University', value: board, options: choices.boards, onChanged: (v) => setState(() => board = v ?? board)),
              const SizedBox(height: 10),
              _dateField(ctx, 'Year / Date of Passing *', dateCtrl),
              const SizedBox(height: 10),
              TextField(controller: rollCtrl, decoration: const InputDecoration(labelText: 'Roll Number *', border: OutlineInputBorder())),
              const SizedBox(height: 10),
              _dropdownField(label: 'Score Type', value: scoreType, options: choices.scoreTypes, onChanged: (v) => setState(() => scoreType = v ?? scoreType)),
              const SizedBox(height: 10),
              TextField(controller: scoreCtrl, decoration: const InputDecoration(labelText: 'Marks / Score *', border: OutlineInputBorder())),
              _fileTile(ctx, 'Admit Card', admitFile, (f) => setState(() => admitFile = f)),
              _fileTile(ctx, 'Marksheet', marksheetFile, (f) => setState(() => marksheetFile = f)),
              _fileTile(ctx, 'Passing Cert', passingFile, (f) => setState(() => passingFile = f)),
              if (error != null) Text(error!, style: const TextStyle(color: Colors.red)),
              const SizedBox(height: 12),
              FilledButton(
                onPressed: saving
                    ? null
                    : () async {
                        setState(() {
                          saving = true;
                          error = null;
                        });
                        try {
                          final files = <String, File>{};
                          if (admitFile != null) files['admit'] = admitFile!;
                          if (marksheetFile != null) files['marksheet'] = marksheetFile!;
                          if (passingFile != null) files['passing'] = passingFile!;
                          await service.saveChildRecord(
                            resource: 'educations',
                            recordId: existing?.id,
                            fields: {
                              'person': personId.toString(),
                              'exam_passed': exam,
                              'board': board,
                              'year_of_pass': dateCtrl.text.trim(),
                              'roll_no': rollCtrl.text.trim(),
                              'cgpa_perc': scoreType,
                              'scored': scoreCtrl.text.trim(),
                            },
                            files: files,
                          );
                          if (ctx.mounted) Navigator.pop(ctx, true);
                        } catch (e) {
                          setState(() {
                            error = e.toString();
                            saving = false;
                          });
                        }
                      },
                child: saving ? const SizedBox(height: 20, width: 20, child: CircularProgressIndicator(strokeWidth: 2)) : const Text('Save Education'),
              ),
            ],
          ),
        ),
      ),
    ),
  );
  return saved == true;
}

Future<bool> showSpecialFormSheet(
  BuildContext context, {
  required FamilyService service,
  required AppChoices choices,
  required int personId,
  SpecialItem? existing,
}) async {
  var sem = existing?.examPassed.isNotEmpty == true ? existing!.examPassed : (choices.degreeChoices.isNotEmpty ? choices.degreeChoices.first.value : 'sem1');
  var scoreType = existing?.cgpaPerc.isNotEmpty == true ? existing!.cgpaPerc : 'CGPA';
  final specCtrl = TextEditingController(text: existing?.specialisation ?? '');
  final dateCtrl = TextEditingController(text: existing?.yearOfPass ?? '');
  final scoreCtrl = TextEditingController(text: existing?.scored ?? '');
  File? admitFile;
  File? marksheetFile;
  var saving = false;
  String? error;

  final saved = await showModalBottomSheet<bool>(
    context: context,
    isScrollControlled: true,
    builder: (ctx) => StatefulBuilder(
      builder: (ctx, setState) => Padding(
        padding: EdgeInsets.only(left: 16, right: 16, top: 16, bottom: MediaQuery.of(ctx).viewInsets.bottom + 16),
        child: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Text(existing == null ? 'Add Higher Education' : 'Update Higher Education', style: Theme.of(ctx).textTheme.titleLarge),
              const SizedBox(height: 12),
              _dropdownField(label: 'Semester / Part', value: sem, options: choices.degreeChoices, onChanged: (v) => setState(() => sem = v ?? sem)),
              const SizedBox(height: 10),
              TextField(controller: specCtrl, decoration: const InputDecoration(labelText: 'Course / Specialisation *', border: OutlineInputBorder())),
              const SizedBox(height: 10),
              _dateField(ctx, 'Year / Date of Passing *', dateCtrl),
              const SizedBox(height: 10),
              _dropdownField(label: 'Score Type', value: scoreType, options: choices.scoreTypes, onChanged: (v) => setState(() => scoreType = v ?? scoreType)),
              const SizedBox(height: 10),
              TextField(controller: scoreCtrl, decoration: const InputDecoration(labelText: 'Marks / Score *', border: OutlineInputBorder())),
              _fileTile(ctx, 'Admit Card', admitFile, (f) => setState(() => admitFile = f)),
              _fileTile(ctx, 'Marksheet', marksheetFile, (f) => setState(() => marksheetFile = f)),
              if (error != null) Text(error!, style: const TextStyle(color: Colors.red)),
              const SizedBox(height: 12),
              FilledButton(
                onPressed: saving
                    ? null
                    : () async {
                        setState(() {
                          saving = true;
                          error = null;
                        });
                        try {
                          final files = <String, File>{};
                          if (admitFile != null) files['admit'] = admitFile!;
                          if (marksheetFile != null) files['marksheet'] = marksheetFile!;
                          await service.saveChildRecord(
                            resource: 'specials',
                            recordId: existing?.id,
                            fields: {
                              'person': personId.toString(),
                              'exam_passed': sem,
                              'specialisation': specCtrl.text.trim(),
                              'year_of_pass': dateCtrl.text.trim(),
                              'cgpa_perc': scoreType,
                              'scored': scoreCtrl.text.trim(),
                            },
                            files: files,
                          );
                          if (ctx.mounted) Navigator.pop(ctx, true);
                        } catch (e) {
                          setState(() {
                            error = e.toString();
                            saving = false;
                          });
                        }
                      },
                child: saving ? const SizedBox(height: 20, width: 20, child: CircularProgressIndicator(strokeWidth: 2)) : const Text('Save Record'),
              ),
            ],
          ),
        ),
      ),
    ),
  );
  return saved == true;
}
