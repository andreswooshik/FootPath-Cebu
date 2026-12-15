import 'package:flutter/material.dart';

import 'package:footpath_cebu/domain/entities/player.dart';
import 'package:footpath_cebu/presentation/widgets/app_status_chip.dart';
import 'package:footpath_cebu/presentation/theme/app_theme.dart';

/// Privacy-safe eligibility copy shared by player, guardian, and coach views.
/// It describes only the approved status flag and never infers school details.
String eligibilityStatusMessage(EligibilityStatus status) => switch (status) {
  EligibilityStatus.eligible => 'Eligible to play',
  EligibilityStatus.notEligible => 'Not currently eligible to play',
  EligibilityStatus.pending => 'Awaiting eligibility clearance',
  EligibilityStatus.academicWarning => 'Academic eligibility warning',
};

/// A colour-coded chip for a single [EligibilityStatus] value.
class EligibilityBadge extends StatelessWidget {
  const EligibilityBadge({
    super.key,
    required this.status,
    this.applicable = true,
  });

  final EligibilityStatus status;
  final bool applicable;

  @override
  Widget build(BuildContext context) {
    final tone = !applicable
        ? AppStatusTone.neutral
        : switch (status) {
            EligibilityStatus.eligible => AppStatusTone.success,
            EligibilityStatus.notEligible => AppStatusTone.danger,
            EligibilityStatus.pending => AppStatusTone.pending,
            EligibilityStatus.academicWarning => AppStatusTone.warning,
          };

    return AppStatusChip(
      label: applicable ? status.label : 'Eligibility N/A',
      tone: tone,
    );
  }
}

Color eligibilityColor(EligibilityStatus status) => switch (status) {
  EligibilityStatus.eligible => AppColors.teal,
  EligibilityStatus.notEligible => AppColors.danger,
  EligibilityStatus.pending => AppColors.warning,
  EligibilityStatus.academicWarning => AppColors.coral,
};
