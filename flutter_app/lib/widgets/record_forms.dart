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

const List<ChoiceOption> _defaultRelationOptions = [
  ChoiceOption(value: '', label: 'Not specified'),
  ChoiceOption(value: 'wife', label: 'Wife'),
  ChoiceOption(value: 'husband', label: 'Husband'),
  ChoiceOption(value: 'father', label: 'Father'),
  ChoiceOption(value: 'mother', label: 'Mother'),
  ChoiceOption(value: 'son', label: 'Son'),
  ChoiceOption(value: 'daughter', label: 'Daughter'),
  ChoiceOption(value: 'brother', label: 'Brother'),
  ChoiceOption(value: 'sister', label: 'Sister'),
  ChoiceOption(value: 'grandfather', label: 'Grandfather'),
  ChoiceOption(value: 'grandmother', label: 'Grandmother'),
  ChoiceOption(value: 'self', label: 'Self (Primary)'),
  ChoiceOption(value: 'other', label: 'Other Relative'),
];

const List<ChoiceOption> _defaultGenderOptions = [
  ChoiceOption(value: '', label: 'Not specified'),
  ChoiceOption(value: 'male', label: 'Male'),
  ChoiceOption(value: 'female', label: 'Female'),
  ChoiceOption(value: 'other', label: 'Other'),
];

const List<ChoiceOption> _defaultBloodGroupOptions = [
  ChoiceOption(value: '', label: 'Not specified'),
  ChoiceOption(value: 'A+', label: 'A+'),
  ChoiceOption(value: 'A-', label: 'A-'),
  ChoiceOption(value: 'B+', label: 'B+'),
  ChoiceOption(value: 'B-', label: 'B-'),
  ChoiceOption(value: 'AB+', label: 'AB+'),
  ChoiceOption(value: 'AB-', label: 'AB-'),
  ChoiceOption(value: 'O+', label: 'O+'),
  ChoiceOption(value: 'O-', label: 'O-'),
];

String _inferGenderFromRelation(String relation) {
  switch (relation.trim().toLowerCase()) {
    case 'father':
    case 'husband':
    case 'son':
    case 'brother':
    case 'grandfather':
      return 'male';
    case 'mother':
    case 'wife':
    case 'daughter':
    case 'sister':
    case 'grandmother':
      return 'female';
    default:
      return '';
  }
}

Future<bool> showPersonFormSheet(
  BuildContext context, {
  required FamilyService service,
  required AppChoices choices,
  PersonModel? existing,
  bool isOwnProfile = false,
  List<PersonModel> people = const [],
  String? initialRelation,
}) async {
  final nameCtrl = TextEditingController(text: existing?.name ?? '');
  final phoneCtrl = TextEditingController(text: existing?.phone ?? '');
  final dobCtrl = TextEditingController(text: existing?.dob ?? '');
  final birthPlaceCtrl = TextEditingController(text: existing?.birthPlace ?? '');
  final livingPlaceCtrl = TextEditingController(text: existing?.livingPlace ?? '');
  final dodCtrl = TextEditingController(text: existing?.dateOfDeath ?? '');
  final fatherCtrl = TextEditingController(text: existing?.fatherDisplay ?? '');
  final motherCtrl = TextEditingController(text: existing?.motherDisplay ?? '');
  var vaccine = existing?.vaccine.isNotEmpty == true ? existing!.vaccine : 'unknown';
  var bloodGroup = existing?.bloodGroup ?? '';
  var isDeceased = existing?.isDeceased ?? false;
  var relation = (existing?.relation.isNotEmpty == true)
      ? existing!.relation
      : (initialRelation ?? (isOwnProfile ? 'self' : ''));
  var gender = (existing?.gender.isNotEmpty == true)
      ? existing!.gender
      : _inferGenderFromRelation(relation);
  var genderManuallyPicked = existing?.gender.isNotEmpty == true;
  final genderOptions = choices.genderChoices.isNotEmpty
      ? [const ChoiceOption(value: '', label: 'Not specified'), ...choices.genderChoices]
      : _defaultGenderOptions;
  final bloodGroupOptions = choices.bloodGroupChoices.isNotEmpty
      ? [const ChoiceOption(value: '', label: 'Not specified'), ...choices.bloodGroupChoices]
      : _defaultBloodGroupOptions;
  final relationOptions = choices.relationChoices.isNotEmpty
      ? [const ChoiceOption(value: '', label: 'Not specified'), ...choices.relationChoices]
      : _defaultRelationOptions;
  final spouseChoices = people.where((p) => p.id != existing?.id).toList();
  int? spouseId = existing?.spouseId;
  if (spouseId != null && !spouseChoices.any((p) => p.id == spouseId)) {
    spouseId = null;
  }
  int? fatherPersonId = existing?.fatherPersonId;
  if (fatherPersonId != null && !spouseChoices.any((p) => p.id == fatherPersonId)) {
    fatherPersonId = null;
  }
  int? motherPersonId = existing?.motherPersonId;
  if (motherPersonId != null && !spouseChoices.any((p) => p.id == motherPersonId)) {
    motherPersonId = null;
  }
  final validSiblingIds = spouseChoices.map((p) => p.id).toSet();
  final selectedSiblingIds = <int>{
    for (final sid in (existing?.siblings ?? const <int>[]))
      if (validSiblingIds.contains(sid)) sid,
  };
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
              _dropdownField(
                label: 'Gender (Male / Female)',
                value: gender,
                options: genderOptions,
                onChanged: (v) {
                  setState(() {
                    gender = v ?? '';
                    genderManuallyPicked = true;
                  });
                },
              ),
              const SizedBox(height: 10),
              _dropdownField(
                label: 'Relationship (e.g. Wife, Father, Mother)',
                value: relation,
                options: relationOptions,
                onChanged: (v) {
                  setState(() {
                    relation = v ?? '';
                    if (!genderManuallyPicked) {
                      final inferred = _inferGenderFromRelation(relation);
                      if (inferred.isNotEmpty) gender = inferred;
                    }
                  });
                },
              ),
              if (spouseChoices.isNotEmpty) ...[
                const SizedBox(height: 10),
                DropdownButtonFormField<int?>(
                  value: spouseId,
                  decoration: const InputDecoration(
                    labelText: 'Spouse (Wife / Husband)',
                    border: OutlineInputBorder(),
                  ),
                  items: [
                    const DropdownMenuItem<int?>(value: null, child: Text('None')),
                    ...spouseChoices.map(
                      (p) => DropdownMenuItem<int?>(
                        value: p.id,
                        child: Text(
                          p.name.isNotEmpty ? p.name : 'Member #${p.id}',
                          overflow: TextOverflow.ellipsis,
                        ),
                      ),
                    ),
                  ],
                  onChanged: (v) => setState(() => spouseId = v),
                ),
                const SizedBox(height: 10),
                DropdownButtonFormField<int?>(
                  value: fatherPersonId,
                  decoration: const InputDecoration(
                    labelText: 'Father (Existing Member Profile)',
                    border: OutlineInputBorder(),
                  ),
                  items: [
                    const DropdownMenuItem<int?>(value: null, child: Text('Type name below instead')),
                    ...spouseChoices.map(
                      (p) => DropdownMenuItem<int?>(
                        value: p.id,
                        child: Text(
                          p.name.isNotEmpty ? p.name : 'Member #${p.id}',
                          overflow: TextOverflow.ellipsis,
                        ),
                      ),
                    ),
                  ],
                  onChanged: (v) {
                    setState(() => fatherPersonId = v);
                    if (v != null) {
                      final chosen = spouseChoices.firstWhere((p) => p.id == v);
                      if (chosen.name.isNotEmpty) fatherCtrl.text = chosen.name;
                    }
                  },
                ),
                const SizedBox(height: 10),
                DropdownButtonFormField<int?>(
                  value: motherPersonId,
                  decoration: const InputDecoration(
                    labelText: 'Mother (Existing Member Profile)',
                    border: OutlineInputBorder(),
                  ),
                  items: [
                    const DropdownMenuItem<int?>(value: null, child: Text('Type name below instead')),
                    ...spouseChoices.map(
                      (p) => DropdownMenuItem<int?>(
                        value: p.id,
                        child: Text(
                          p.name.isNotEmpty ? p.name : 'Member #${p.id}',
                          overflow: TextOverflow.ellipsis,
                        ),
                      ),
                    ),
                  ],
                  onChanged: (v) {
                    setState(() => motherPersonId = v);
                    if (v != null) {
                      final chosen = spouseChoices.firstWhere((p) => p.id == v);
                      if (chosen.name.isNotEmpty) motherCtrl.text = chosen.name;
                    }
                  },
                ),
                const SizedBox(height: 10),
                const Text(
                  'Siblings (Bhai / Behan — works even if parents are unknown)',
                  style: TextStyle(fontSize: 12, fontWeight: FontWeight.w600),
                ),
                const SizedBox(height: 6),
                Wrap(
                  spacing: 6,
                  runSpacing: 6,
                  children: spouseChoices
                      .map(
                        (p) => FilterChip(
                          label: Text(p.name.isNotEmpty ? p.name : 'Member #${p.id}'),
                          selected: selectedSiblingIds.contains(p.id),
                          onSelected: (selected) {
                            setState(() {
                              if (selected) {
                                selectedSiblingIds.add(p.id);
                              } else {
                                selectedSiblingIds.remove(p.id);
                              }
                            });
                          },
                        ),
                      )
                      .toList(),
                ),
              ],
              const SizedBox(height: 10),
              TextField(controller: phoneCtrl, keyboardType: TextInputType.phone, decoration: const InputDecoration(labelText: 'Phone Number', border: OutlineInputBorder())),
              const SizedBox(height: 10),
              _dateField(ctx, 'Date of Birth (YYYY-MM-DD)', dobCtrl),
              const SizedBox(height: 10),
              TextField(
                controller: birthPlaceCtrl,
                decoration: const InputDecoration(labelText: 'Birth Place (optional)', border: OutlineInputBorder()),
              ),
              const SizedBox(height: 10),
              TextField(
                controller: livingPlaceCtrl,
                decoration: const InputDecoration(labelText: 'Living Place / Current Address (optional)', border: OutlineInputBorder()),
              ),
              const SizedBox(height: 10),
              _dropdownField(
                label: 'Blood Group (optional)',
                value: bloodGroup,
                options: bloodGroupOptions,
                onChanged: (v) => setState(() => bloodGroup = v ?? ''),
              ),
              const SizedBox(height: 6),
              SwitchListTile(
                contentPadding: EdgeInsets.zero,
                title: const Text('Deceased (Late / Mrit)'),
                subtitle: const Text('Mark if this family member has passed away'),
                value: isDeceased,
                onChanged: (v) => setState(() => isDeceased = v),
              ),
              TextFormField(
                controller: dodCtrl,
                readOnly: true,
                decoration: InputDecoration(
                  labelText: 'Date of Death (optional, YYYY-MM-DD)',
                  border: const OutlineInputBorder(),
                  suffixIcon: Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      if (dodCtrl.text.isNotEmpty)
                        IconButton(
                          icon: const Icon(Icons.clear, size: 18),
                          onPressed: () => setState(() => dodCtrl.clear()),
                        ),
                      IconButton(
                        icon: const Icon(Icons.calendar_today, size: 18),
                        onPressed: () async {
                          final d = await _pickDateString(ctx, dodCtrl.text);
                          if (d != null) {
                            setState(() {
                              dodCtrl.text = d;
                              isDeceased = true;
                            });
                          }
                        },
                      ),
                    ],
                  ),
                ),
                onTap: () async {
                  final d = await _pickDateString(ctx, dodCtrl.text);
                  if (d != null) {
                    setState(() {
                      dodCtrl.text = d;
                      isDeceased = true;
                    });
                  }
                },
              ),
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
                            'gender': gender,
                            'relation': relation,
                            'spouse': spouseId?.toString() ?? '',
                            'father_person': fatherPersonId?.toString() ?? '',
                            'mother_person': motherPersonId?.toString() ?? '',
                            'phone': phoneCtrl.text.trim(),
                            'birth_place': birthPlaceCtrl.text.trim(),
                            'living_place': livingPlaceCtrl.text.trim(),
                            'father_name': fatherCtrl.text.trim(),
                            'mother_name': motherCtrl.text.trim(),
                            'blood_group': bloodGroup,
                            'is_deceased': (isDeceased || dodCtrl.text.trim().isNotEmpty).toString(),
                            'vaccine': vaccine,
                          };
                          if (dobCtrl.text.trim().isNotEmpty) {
                            fields['dob'] = dobCtrl.text.trim();
                          }
                          if (dodCtrl.text.trim().isNotEmpty) {
                            fields['date_of_death'] = dodCtrl.text.trim();
                          } else if (existing != null) {
                            fields['date_of_death'] = '';
                          }
                          if (isOwnProfile) {
                            await service.updateProfile(
                              fields: fields,
                              imageFile: photo,
                              siblings: spouseChoices.isNotEmpty ? selectedSiblingIds.toList() : null,
                            );
                          } else {
                            await service.saveFamilyMember(
                              personId: existing?.id,
                              fields: fields,
                              imageFile: photo,
                              siblings: spouseChoices.isNotEmpty ? selectedSiblingIds.toList() : null,
                            );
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

Widget _memberDropdownField({
  required String label,
  required int selectedPersonId,
  required List<PersonModel> people,
  required ValueChanged<int> onChanged,
}) {
  final options = people
      .map(
        (p) => ChoiceOption(
          value: p.id.toString(),
          label: p.name.isNotEmpty ? p.name : 'Member #${p.id}',
          group: '',
        ),
      )
      .toList();
  return _dropdownField(
    label: label,
    value: selectedPersonId.toString(),
    options: options,
    onChanged: (v) {
      final parsed = int.tryParse(v ?? '');
      if (parsed != null) onChanged(parsed);
    },
  );
}

Future<bool> showIdentyFormSheet(
  BuildContext context, {
  required FamilyService service,
  required AppChoices choices,
  required int personId,
  List<PersonModel> people = const [],
  IdentyItem? existing,
}) async {
  var selectedPersonId = personId;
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
              if (existing != null && people.length > 1) ...[
                _memberDropdownField(
                  label: 'Family Member',
                  selectedPersonId: selectedPersonId,
                  people: people,
                  onChanged: (id) => setState(() => selectedPersonId = id),
                ),
                const SizedBox(height: 10),
              ],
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
                            'person': selectedPersonId.toString(),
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
  List<PersonModel> people = const [],
  JharsewaItem? existing,
}) async {
  var selectedPersonId = personId;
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
              if (existing != null && people.length > 1) ...[
                _memberDropdownField(
                  label: 'Family Member',
                  selectedPersonId: selectedPersonId,
                  people: people,
                  onChanged: (id) => setState(() => selectedPersonId = id),
                ),
                const SizedBox(height: 10),
              ],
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
                            'person': selectedPersonId.toString(),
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

Future<bool> showLandRecordFormSheet(
  BuildContext context, {
  required FamilyService service,
  required AppChoices choices,
  required int personId,
  List<PersonModel> people = const [],
  LandRecordItem? existing,
}) async {
  var selectedPersonId = personId;
  const fallbackTypes = [
    ChoiceOption(value: 'register2', label: 'Register-II (Jamabandi)', group: ''),
    ChoiceOption(value: 'khatiyan', label: 'Khatiyan / Record of Rights', group: ''),
    ChoiceOption(value: 'sale_deed', label: 'Sale Deed / Registry (Kewala)', group: ''),
    ChoiceOption(value: 'mutation', label: 'Mutation Order / Correction Slip', group: ''),
    ChoiceOption(value: 'lagan', label: 'Land Revenue / Lagan Receipt', group: ''),
    ChoiceOption(value: 'lpc', label: 'Land Possession Certificate (LPC)', group: ''),
    ChoiceOption(value: 'map', label: 'Naksha / Plot Map', group: ''),
    ChoiceOption(value: 'other', label: 'Other Land Document', group: ''),
  ];
  final docTypeOptions = choices.landDocTypes.isNotEmpty ? choices.landDocTypes : fallbackTypes;
  var docType = existing?.docType.isNotEmpty == true ? existing!.docType : docTypeOptions.first.value;
  final districtCtrl = TextEditingController(text: existing?.district ?? '');
  final anchalCtrl = TextEditingController(text: existing?.anchal ?? '');
  final mauzaCtrl = TextEditingController(text: existing?.mauza ?? '');
  final khataCtrl = TextEditingController(text: existing?.khataNo ?? '');
  final plotCtrl = TextEditingController(text: existing?.plotNo ?? '');
  final areaCtrl = TextEditingController(text: existing?.area ?? '');
  final refCtrl = TextEditingController(text: existing?.receiptOrRef ?? '');
  final ownersCtrl = TextEditingController(text: existing?.recordedOwners ?? '');
  final dateCtrl = TextEditingController(text: existing?.recordDate ?? '');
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
              Text(existing == null ? 'Add Land / Property Record' : 'Update Land Record', style: Theme.of(ctx).textTheme.titleLarge),
              const SizedBox(height: 12),
              if (existing != null && people.length > 1) ...[
                _memberDropdownField(
                  label: 'Family Member',
                  selectedPersonId: selectedPersonId,
                  people: people,
                  onChanged: (id) => setState(() => selectedPersonId = id),
                ),
                const SizedBox(height: 10),
              ],
              _dropdownField(
                label: 'Document Type',
                value: docType,
                options: docTypeOptions,
                onChanged: (v) => setState(() => docType = v ?? docType),
              ),
              const SizedBox(height: 10),
              TextField(controller: districtCtrl, decoration: const InputDecoration(labelText: 'District', border: OutlineInputBorder())),
              const SizedBox(height: 10),
              TextField(controller: anchalCtrl, decoration: const InputDecoration(labelText: 'Anchal / Circle', border: OutlineInputBorder())),
              const SizedBox(height: 10),
              TextField(controller: mauzaCtrl, decoration: const InputDecoration(labelText: 'Mauza / Village', border: OutlineInputBorder())),
              const SizedBox(height: 10),
              TextField(controller: khataCtrl, decoration: const InputDecoration(labelText: 'Khata / Holding No', border: OutlineInputBorder())),
              const SizedBox(height: 10),
              TextField(controller: plotCtrl, decoration: const InputDecoration(labelText: 'Plot / Khasra No', border: OutlineInputBorder())),
              const SizedBox(height: 10),
              TextField(controller: areaCtrl, decoration: const InputDecoration(labelText: 'Area / Rakba', border: OutlineInputBorder())),
              const SizedBox(height: 10),
              TextField(controller: refCtrl, decoration: const InputDecoration(labelText: 'Receipt / Deed / Case No', border: OutlineInputBorder())),
              const SizedBox(height: 10),
              TextField(controller: ownersCtrl, decoration: const InputDecoration(labelText: 'Recorded Raiyats / Owners', border: OutlineInputBorder())),
              const SizedBox(height: 10),
              _dateField(ctx, 'Document / Receipt Date (optional)', dateCtrl),
              const SizedBox(height: 10),
              TextField(controller: remarkCtrl, decoration: const InputDecoration(labelText: 'Notes / Remark', border: OutlineInputBorder())),
              const SizedBox(height: 6),
              _fileTile(ctx, 'Land Document (PDF/Image)', docFile, (f) => setState(() => docFile = f)),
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
                            'person': selectedPersonId.toString(),
                            'doc_type': docType,
                            'district': districtCtrl.text.trim(),
                            'anchal': anchalCtrl.text.trim(),
                            'mauza': mauzaCtrl.text.trim(),
                            'khata_no': khataCtrl.text.trim(),
                            'plot_no': plotCtrl.text.trim(),
                            'area': areaCtrl.text.trim(),
                            'receipt_or_ref': refCtrl.text.trim(),
                            'recorded_owners': ownersCtrl.text.trim(),
                            'remark': remarkCtrl.text.trim(),
                          };
                          if (dateCtrl.text.trim().isNotEmpty) {
                            fields['record_date'] = dateCtrl.text.trim();
                          }
                          await service.saveChildRecord(
                            resource: 'land-records',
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
                child: saving ? const SizedBox(height: 20, width: 20, child: CircularProgressIndicator(strokeWidth: 2)) : const Text('Save Land Record'),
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
  List<PersonModel> people = const [],
  EducationItem? existing,
}) async {
  var selectedPersonId = personId;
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
              if (existing != null && people.length > 1) ...[
                _memberDropdownField(
                  label: 'Family Member',
                  selectedPersonId: selectedPersonId,
                  people: people,
                  onChanged: (id) => setState(() => selectedPersonId = id),
                ),
                const SizedBox(height: 10),
              ],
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
                              'person': selectedPersonId.toString(),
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
  List<PersonModel> people = const [],
  SpecialItem? existing,
}) async {
  var selectedPersonId = personId;
  var sem = existing?.examPassed.isNotEmpty == true ? existing!.examPassed : (choices.degreeChoices.isNotEmpty ? choices.degreeChoices.first.value : 'sem1');
  var scoreType = existing?.cgpaPerc.isNotEmpty == true ? existing!.cgpaPerc : 'CGPA';
  final specCtrl = TextEditingController(text: existing?.specialisation ?? '');
  final rollCtrl = TextEditingController(text: existing?.rollNo ?? '');
  final regCtrl = TextEditingController(text: existing?.regNo ?? '');
  final sgpaCtrl = TextEditingController(text: existing?.sgpa ?? '');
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
              if (existing != null && people.length > 1) ...[
                _memberDropdownField(
                  label: 'Family Member',
                  selectedPersonId: selectedPersonId,
                  people: people,
                  onChanged: (id) => setState(() => selectedPersonId = id),
                ),
                const SizedBox(height: 10),
              ],
              _dropdownField(label: 'Semester / Part', value: sem, options: choices.degreeChoices, onChanged: (v) => setState(() => sem = v ?? sem)),
              const SizedBox(height: 10),
              TextField(controller: specCtrl, decoration: const InputDecoration(labelText: 'Course / Specialisation *', border: OutlineInputBorder())),
              const SizedBox(height: 10),
              TextField(controller: rollCtrl, decoration: const InputDecoration(labelText: 'Roll Number (optional)', border: OutlineInputBorder())),
              const SizedBox(height: 10),
              TextField(controller: regCtrl, decoration: const InputDecoration(labelText: 'Registration Number (optional)', border: OutlineInputBorder())),
              const SizedBox(height: 10),
              _dateField(ctx, 'Year / Date of Passing *', dateCtrl),
              const SizedBox(height: 10),
              _dropdownField(label: 'Score Type', value: scoreType, options: choices.scoreTypes, onChanged: (v) => setState(() => scoreType = v ?? scoreType)),
              const SizedBox(height: 10),
              TextField(controller: scoreCtrl, decoration: const InputDecoration(labelText: 'Marks / Score *', border: OutlineInputBorder())),
              const SizedBox(height: 10),
              TextField(controller: sgpaCtrl, decoration: const InputDecoration(labelText: 'SGPA / Aggregate (optional)', border: OutlineInputBorder())),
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
                              'person': selectedPersonId.toString(),
                              'exam_passed': sem,
                              'specialisation': specCtrl.text.trim(),
                              'roll_no': rollCtrl.text.trim(),
                              'reg_no': regCtrl.text.trim(),
                              'sgpa': sgpaCtrl.text.trim(),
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

class MoveSourceSlot {
  final String field;
  final String label;
  final String? filename;

  const MoveSourceSlot({
    required this.field,
    required this.label,
    this.filename,
  });
}

Future<bool> showMoveDocumentSheet(
  BuildContext context, {
  required FamilyService service,
  required AppChoices choices,
  required List<PersonModel> people,
  required int currentPersonId,
  required String sourceKind,
  required int sourceId,
  required List<MoveSourceSlot> sourceSlots,
  String initialCertNo = '',
  String initialRemark = '',
  String initialTokenNo = '',
  String initialDateOfIssue = '',
  String initialYearOfPass = '',
  String initialRollNo = '',
  String initialScored = '',
  String initialSpecialisation = '',
}) async {
  if (sourceSlots.isEmpty || people.isEmpty) return false;

  var sourceField = sourceSlots.first.field;
  var targetPersonId = currentPersonId;
  var targetKind = sourceKind;
  var targetField = sourceField;
  var idType = choices.idTypes.isNotEmpty ? choices.idTypes.first.value : 'other';
  var jharType = choices.jharsewaTypes.isNotEmpty ? choices.jharsewaTypes.first.value : 'resident';
  var eduExam = choices.exams.isNotEmpty ? choices.exams.first.value : '10';
  var eduBoard = choices.boards.isNotEmpty ? choices.boards.first.value : 'cbse';
  var specialExam = choices.degreeChoices.isNotEmpty ? choices.degreeChoices.first.value : 'sem1';
  var landDocType = choices.landDocTypes.isNotEmpty ? choices.landDocTypes.first.value : 'register2';
  var deleteSource = sourceKind == 'identy' || sourceKind == 'jharsewa' || sourceKind == 'land';
  var saving = false;
  String? error;

  final todayIso = DateTime.now().toIso8601String().split('T').first;
  final certCtrl = TextEditingController(text: initialCertNo);
  final remarkCtrl = TextEditingController(text: initialRemark);
  final tokenCtrl = TextEditingController(text: initialTokenNo);
  final issueDateCtrl = TextEditingController(text: initialDateOfIssue.isNotEmpty ? initialDateOfIssue : todayIso);
  final yearPassCtrl = TextEditingController(text: initialYearOfPass.isNotEmpty ? initialYearOfPass : todayIso);
  final rollCtrl = TextEditingController(text: initialRollNo);
  final scoreCtrl = TextEditingController(text: initialScored);
  final specCtrl = TextEditingController(text: initialSpecialisation);
  final districtCtrl = TextEditingController();
  final khataCtrl = TextEditingController();
  final plotCtrl = TextEditingController();
  final areaCtrl = TextEditingController();

  List<ChoiceOption> slotsForKind(String kind) {
    switch (kind) {
      case 'identy':
        return const [ChoiceOption(value: 'idcard', label: 'ID Document', group: '')];
      case 'jharsewa':
        return const [ChoiceOption(value: 'document', label: 'Certificate File', group: '')];
      case 'land':
        return const [ChoiceOption(value: 'document', label: 'Land Document', group: '')];
      case 'education':
        return const [
          ChoiceOption(value: 'marksheet', label: 'Marksheet', group: ''),
          ChoiceOption(value: 'passing', label: 'Passing Certificate', group: ''),
          ChoiceOption(value: 'admit', label: 'Admit Card', group: ''),
        ];
      case 'special':
        return const [
          ChoiceOption(value: 'marksheet', label: 'Marksheet', group: ''),
          ChoiceOption(value: 'admit', label: 'Admit Card', group: ''),
        ];
      case 'person':
        return const [ChoiceOption(value: 'image', label: 'Profile Photo', group: '')];
      default:
        return const [];
    }
  }

  final saved = await showModalBottomSheet<bool>(
    context: context,
    isScrollControlled: true,
    builder: (ctx) => StatefulBuilder(
      builder: (ctx, setState) {
        final activeSlot = sourceSlots.firstWhere(
          (s) => s.field == sourceField,
          orElse: () => sourceSlots.first,
        );
        final canMoveAsProfilePhoto = _isImageFilePath(activeSlot.filename ?? '');
        final kindOptions = <ChoiceOption>[
          const ChoiceOption(value: 'identy', label: 'Identity Card', group: ''),
          const ChoiceOption(value: 'jharsewa', label: 'State Certificate (Jharsewa)', group: ''),
          const ChoiceOption(value: 'education', label: 'Education', group: ''),
          const ChoiceOption(value: 'special', label: 'Higher Education / Semesters', group: ''),
          const ChoiceOption(value: 'land', label: 'Land / Property Record', group: ''),
          if (canMoveAsProfilePhoto) const ChoiceOption(value: 'person', label: 'Profile Photo', group: ''),
        ];
        final targetSlots = slotsForKind(targetKind);
        if (!targetSlots.any((o) => o.value == targetField) && targetSlots.isNotEmpty) {
          targetField = targetSlots.first.value;
        }

        return Padding(
          padding: EdgeInsets.only(left: 16, right: 16, top: 16, bottom: MediaQuery.of(ctx).viewInsets.bottom + 16),
          child: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Text('Move / Change Category', style: Theme.of(ctx).textTheme.titleLarge),
                const SizedBox(height: 12),
                if (sourceSlots.length > 1) ...[
                  _dropdownField(
                    label: 'Source File',
                    value: sourceField,
                    options: sourceSlots
                        .map((s) => ChoiceOption(value: s.field, label: '${s.label} (${s.filename ?? s.field})', group: ''))
                        .toList(),
                    onChanged: (v) {
                      final nextField = v ?? sourceField;
                      final nextSlot = sourceSlots.firstWhere(
                        (s) => s.field == nextField,
                        orElse: () => sourceSlots.first,
                      );
                      setState(() {
                        sourceField = nextField;
                        if (targetKind == 'person' && !_isImageFilePath(nextSlot.filename ?? '')) {
                          targetKind = sourceKind;
                          final opts = slotsForKind(targetKind);
                          if (opts.isNotEmpty) targetField = opts.first.value;
                        }
                      });
                    },
                  ),
                  const SizedBox(height: 10),
                ],
                _memberDropdownField(
                  label: 'Destination Family Member',
                  selectedPersonId: targetPersonId,
                  people: people,
                  onChanged: (id) => setState(() => targetPersonId = id),
                ),
                const SizedBox(height: 10),
                _dropdownField(
                  label: 'Destination Category',
                  value: targetKind,
                  options: kindOptions,
                  onChanged: (v) {
                    final nextKind = v ?? targetKind;
                    setState(() {
                      targetKind = nextKind;
                      final opts = slotsForKind(nextKind);
                      if (opts.isNotEmpty) targetField = opts.first.value;
                    });
                  },
                ),
                if (targetSlots.length > 1) ...[
                  const SizedBox(height: 10),
                  _dropdownField(
                    label: 'Destination File Slot',
                    value: targetField,
                    options: targetSlots,
                    onChanged: (v) => setState(() => targetField = v ?? targetField),
                  ),
                ],
                if (targetKind == 'identy') ...[
                  const SizedBox(height: 10),
                  _dropdownField(
                    label: 'ID Type',
                    value: idType,
                    options: choices.idTypes,
                    onChanged: (v) => setState(() => idType = v ?? idType),
                  ),
                  const SizedBox(height: 10),
                  TextField(controller: certCtrl, decoration: const InputDecoration(labelText: 'ID Number *', border: OutlineInputBorder())),
                  const SizedBox(height: 10),
                  TextField(controller: remarkCtrl, decoration: const InputDecoration(labelText: 'Remark / Notes', border: OutlineInputBorder())),
                ] else if (targetKind == 'jharsewa') ...[
                  const SizedBox(height: 10),
                  _dropdownField(
                    label: 'Certificate Type',
                    value: jharType,
                    options: choices.jharsewaTypes,
                    onChanged: (v) => setState(() => jharType = v ?? jharType),
                  ),
                  const SizedBox(height: 10),
                  TextField(controller: certCtrl, decoration: const InputDecoration(labelText: 'Certificate Number *', border: OutlineInputBorder())),
                  const SizedBox(height: 10),
                  TextField(controller: tokenCtrl, decoration: const InputDecoration(labelText: 'Token Number', border: OutlineInputBorder())),
                  const SizedBox(height: 10),
                  _dateField(ctx, 'Date of Issue (YYYY-MM-DD)', issueDateCtrl),
                ] else if (targetKind == 'education') ...[
                  const SizedBox(height: 10),
                  _dropdownField(label: 'Exam / Class', value: eduExam, options: choices.exams, onChanged: (v) => setState(() => eduExam = v ?? eduExam)),
                  const SizedBox(height: 10),
                  _dropdownField(label: 'Board / University', value: eduBoard, options: choices.boards, onChanged: (v) => setState(() => eduBoard = v ?? eduBoard)),
                  const SizedBox(height: 10),
                  TextField(controller: rollCtrl, decoration: const InputDecoration(labelText: 'Roll Number', border: OutlineInputBorder())),
                  const SizedBox(height: 10),
                  _dateField(ctx, 'Year / Date of Passing', yearPassCtrl),
                  const SizedBox(height: 10),
                  TextField(controller: scoreCtrl, decoration: const InputDecoration(labelText: 'Marks / Score', border: OutlineInputBorder())),
                ] else if (targetKind == 'special') ...[
                  const SizedBox(height: 10),
                  _dropdownField(label: 'Semester / Part', value: specialExam, options: choices.degreeChoices, onChanged: (v) => setState(() => specialExam = v ?? specialExam)),
                  const SizedBox(height: 10),
                  TextField(controller: specCtrl, decoration: const InputDecoration(labelText: 'Course / Specialisation', border: OutlineInputBorder())),
                  const SizedBox(height: 10),
                  _dateField(ctx, 'Year / Date of Passing', yearPassCtrl),
                  const SizedBox(height: 10),
                  TextField(controller: scoreCtrl, decoration: const InputDecoration(labelText: 'Marks / Score', border: OutlineInputBorder())),
                ] else if (targetKind == 'land') ...[
                  const SizedBox(height: 10),
                  _dropdownField(
                    label: 'Document Type',
                    value: landDocType,
                    options: choices.landDocTypes.isNotEmpty
                        ? choices.landDocTypes
                        : const [ChoiceOption(value: 'register2', label: 'Register-II (Jamabandi)', group: '')],
                    onChanged: (v) => setState(() => landDocType = v ?? landDocType),
                  ),
                  const SizedBox(height: 10),
                  TextField(controller: districtCtrl, decoration: const InputDecoration(labelText: 'District', border: OutlineInputBorder())),
                  const SizedBox(height: 10),
                  TextField(controller: khataCtrl, decoration: const InputDecoration(labelText: 'Khata / Holding No', border: OutlineInputBorder())),
                  const SizedBox(height: 10),
                  TextField(controller: plotCtrl, decoration: const InputDecoration(labelText: 'Plot / Khasra No', border: OutlineInputBorder())),
                  const SizedBox(height: 10),
                  TextField(controller: areaCtrl, decoration: const InputDecoration(labelText: 'Area / Rakba', border: OutlineInputBorder())),
                  const SizedBox(height: 10),
                  TextField(controller: remarkCtrl, decoration: const InputDecoration(labelText: 'Notes / Remark', border: OutlineInputBorder())),
                ],
                if (sourceKind != 'person')
                  CheckboxListTile(
                    contentPadding: EdgeInsets.zero,
                    value: deleteSource,
                    onChanged: saving ? null : (v) => setState(() => deleteSource = v ?? false),
                    title: const Text('Remove original entry after moving'),
                  ),
                if (error != null) ...[
                  const SizedBox(height: 4),
                  Text(error!, style: const TextStyle(color: Colors.red)),
                ],
                const SizedBox(height: 10),
                FilledButton.icon(
                  onPressed: saving
                      ? null
                      : () async {
                          setState(() {
                            saving = true;
                            error = null;
                          });
                          try {
                            final metadata = <String, String>{};
                            if (targetKind == 'identy') {
                              metadata['id_type'] = idType;
                              metadata['cert_no'] = certCtrl.text.trim();
                              metadata['remark'] = remarkCtrl.text.trim();
                            } else if (targetKind == 'jharsewa') {
                              metadata['type'] = jharType;
                              metadata['cert_no'] = certCtrl.text.trim();
                              metadata['token_no'] = tokenCtrl.text.trim();
                              metadata['date_of_issue'] = issueDateCtrl.text.trim();
                            } else if (targetKind == 'education') {
                              metadata['exam_passed'] = eduExam;
                              metadata['board'] = eduBoard;
                              metadata['roll_no'] = rollCtrl.text.trim();
                              metadata['year_of_pass'] = yearPassCtrl.text.trim();
                              metadata['scored'] = scoreCtrl.text.trim();
                            } else if (targetKind == 'special') {
                              metadata['exam_passed'] = specialExam;
                              metadata['specialisation'] = specCtrl.text.trim();
                              metadata['year_of_pass'] = yearPassCtrl.text.trim();
                              metadata['scored'] = scoreCtrl.text.trim();
                            } else if (targetKind == 'land') {
                              metadata['doc_type'] = landDocType;
                              metadata['district'] = districtCtrl.text.trim();
                              metadata['khata_no'] = khataCtrl.text.trim();
                              metadata['plot_no'] = plotCtrl.text.trim();
                              metadata['area'] = areaCtrl.text.trim();
                              metadata['remark'] = remarkCtrl.text.trim();
                            }

                            final attachToSameRecord =
                                targetKind == sourceKind &&
                                targetPersonId == currentPersonId &&
                                (sourceKind == 'education' || sourceKind == 'special');

                            await service.moveDocument(
                              sourceKind: sourceKind,
                              sourceId: sourceId,
                              sourceField: sourceField,
                              targetPersonId: targetPersonId,
                              targetKind: targetKind,
                              targetField: targetField,
                              targetRecordId: attachToSameRecord ? sourceId : null,
                              deleteSource: attachToSameRecord ? false : deleteSource,
                              metadata: metadata,
                            );
                            if (ctx.mounted) Navigator.pop(ctx, true);
                          } catch (e) {
                            setState(() {
                              error = e.toString();
                              saving = false;
                            });
                          }
                        },
                  icon: saving
                      ? const SizedBox(width: 16, height: 16, child: CircularProgressIndicator(strokeWidth: 2))
                      : const Icon(Icons.drive_file_move_outline),
                  label: const Text('Move File'),
                ),
              ],
            ),
          ),
        );
      },
    ),
  );
  return saved == true;
}
