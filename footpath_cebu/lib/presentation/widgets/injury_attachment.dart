import 'dart:typed_data';

import 'package:file_picker/file_picker.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:image_picker/image_picker.dart';
import 'package:footpath_cebu/core/di/providers.dart';
import 'package:footpath_cebu/domain/entities/injury_record.dart';
import 'package:footpath_cebu/domain/entities/upload_limits.dart';
import 'package:footpath_cebu/presentation/providers/error_text.dart';

typedef PickInjuryFile =
    Future<InjuryUpload?> Function({required bool gallery});

final pickInjuryFileProvider = Provider<PickInjuryFile>(
  (ref) => _pickInjuryFile,
);

Future<InjuryUpload?> _pickInjuryFile({required bool gallery}) async {
  final String name;
  final Future<Uint8List> Function() read;
  final int size;
  if (gallery) {
    final photo = await ImagePicker().pickImage(source: ImageSource.gallery);
    if (photo == null) return null;
    name = photo.name;
    size = await photo.length();
    read = photo.readAsBytes;
  } else {
    final file = await FilePicker.pickFile(
      dialogTitle: 'Medical certificate or injury photo',
      type: FileType.custom,
      allowedExtensions: const ['pdf', 'jpg', 'jpeg', 'png'],
    );
    if (file == null) return null;
    name = file.name;
    size = await file.length();
    read = file.readAsBytes;
  }
  if (size > UploadLimits.bytes) {
    throw const FormatException(UploadLimits.tooLarge);
  }
  final type = switch (name.split('.').last.toLowerCase()) {
    'pdf' => 'application/pdf',
    'png' => 'image/png',
    'jpg' || 'jpeg' => 'image/jpeg',
    _ => throw const FormatException('Choose a PDF, JPG or PNG file.'),
  };
  return InjuryUpload(name: name, bytes: await read(), contentType: type);
}

/// Downloads sensitive content only on request, without a persisted file URL.
class InjuryAttachmentAction extends ConsumerStatefulWidget {
  const InjuryAttachmentAction({super.key, required this.record});
  final InjuryRecord record;

  @override
  ConsumerState<InjuryAttachmentAction> createState() =>
      _InjuryAttachmentActionState();
}

class _InjuryAttachmentActionState
    extends ConsumerState<InjuryAttachmentAction> {
  bool _busy = false;

  Future<void> _open() async {
    final record = widget.record;
    final pdf = record.attachmentType == 'application/pdf';
    if (pdf) {
      final proceed = await showDialog<bool>(
        context: context,
        builder: (context) => AlertDialog(
          title: const Text('Save private PDF?'),
          content: const Text(
            'The saved copy will be outside FootPath. Choose a private location on your device.',
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(context),
              child: const Text('Cancel'),
            ),
            FilledButton(
              onPressed: () => Navigator.pop(context, true),
              child: const Text('Choose location'),
            ),
          ],
        ),
      );
      if (!mounted || proceed != true) return;
    }
    setState(() => _busy = true);
    try {
      final bytes = await ref
          .read(injuryRepositoryProvider)
          .fetchAttachment(record);
      if (!mounted ||
          widget.record.id != record.id ||
          ModalRoute.of(context)?.isCurrent == false) {
        return;
      }
      if (pdf) {
        final result = await FilePicker.saveFile(
          fileName: 'injury-report-${record.id}.pdf',
          bytes: bytes,
          mimeType: 'application/pdf',
        );
        if (mounted && result != null) {
          ScaffoldMessenger.of(
            context,
          ).showSnackBar(const SnackBar(content: Text('PDF saved.')));
        }
      } else {
        final photo = ResizeImage.resizeIfNeeded(
          2048,
          null,
          MemoryImage(bytes),
        );
        await showDialog<void>(
          context: context,
          builder: (context) => Dialog.fullscreen(
            child: Scaffold(
              appBar: AppBar(
                title: const Text('Injury photo'),
                leading: const CloseButton(),
              ),
              body: Center(
                child: InteractiveViewer(
                  maxScale: 5,
                  child: Image(
                    image: photo,
                    semanticLabel: 'Attached injury photo',
                    errorBuilder: (_, _, _) =>
                        const Text('Could not display the photo.'),
                  ),
                ),
              ),
            ),
          ),
        );
        await photo.evict();
      }
    } catch (error) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: Text(
              friendlyErrorMessage(
                error,
                'Could not open the attachment. Try again.',
              ),
            ),
          ),
        );
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final pdf = widget.record.attachmentType == 'application/pdf';
    return TextButton.icon(
      onPressed: _busy ? null : _open,
      icon: _busy
          ? const SizedBox.square(
              dimension: 18,
              child: CircularProgressIndicator(strokeWidth: 2),
            )
          : Icon(pdf ? Icons.picture_as_pdf_outlined : Icons.image_outlined),
      label: Text(
        _busy
            ? 'Opening attachment…'
            : pdf
            ? 'Save attached PDF'
            : 'View injury photo',
      ),
    );
  }
}
