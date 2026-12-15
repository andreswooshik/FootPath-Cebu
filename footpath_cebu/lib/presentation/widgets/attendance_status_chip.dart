import 'package:flutter/material.dart';

import 'package:footpath_cebu/domain/entities/attendance.dart';
import 'package:footpath_cebu/presentation/widgets/app_status_chip.dart';

/// A colour-coded chip for a single [AttendanceStatus] value.
class AttendanceStatusChip extends StatelessWidget {
  const AttendanceStatusChip({super.key, required this.status});

  final AttendanceStatus status;

  @override
  Widget build(BuildContext context) {
    final (tone, icon) = switch (status) {
      AttendanceStatus.present => (
        AppStatusTone.success,
        Icons.check_circle_outline,
      ),
      AttendanceStatus.absent => (AppStatusTone.danger, Icons.cancel_outlined),
      AttendanceStatus.excused => (AppStatusTone.info, Icons.info_outline),
    };

    return AppStatusChip(label: status.label, tone: tone, icon: icon);
  }
}
