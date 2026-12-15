import 'package:flutter/material.dart';
import 'package:footpath_cebu/domain/entities/upload_limits.dart';
import 'package:footpath_cebu/presentation/widgets/responsive_content.dart';
import 'package:footpath_cebu/presentation/theme/app_theme.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:image_picker/image_picker.dart';

import 'package:footpath_cebu/core/theme/app_motion.dart';
import 'package:footpath_cebu/domain/entities/development_assessment.dart';
import 'package:footpath_cebu/domain/entities/coordinator_person.dart';
import 'package:footpath_cebu/domain/entities/player.dart';
import 'package:footpath_cebu/domain/entities/player_position.dart';
import 'package:footpath_cebu/domain/entities/player_stats.dart';
import 'package:footpath_cebu/domain/entities/user_profile.dart';
import 'package:footpath_cebu/presentation/providers/error_text.dart';
import 'package:footpath_cebu/presentation/providers/player_photo_controller.dart';
import 'package:footpath_cebu/presentation/providers/player_position_controller.dart';
import 'package:footpath_cebu/presentation/providers/player_stats_providers.dart';
import 'package:footpath_cebu/presentation/providers/squad_providers.dart';
import 'package:footpath_cebu/presentation/screens/coach_assessment_hub_screen.dart';
import 'package:footpath_cebu/presentation/screens/coordinator_person_details_screen.dart';
import 'package:footpath_cebu/presentation/screens/eligibility_history_screen.dart';
import 'package:footpath_cebu/presentation/screens/flag_dispute_screen.dart';
import 'package:footpath_cebu/presentation/screens/injury_history_screen.dart';
import 'package:footpath_cebu/presentation/screens/match_statistics_screen.dart';
import 'package:footpath_cebu/presentation/screens/player_growth_screen.dart';
import 'package:footpath_cebu/presentation/screens/player_stats_screen.dart';
import 'package:footpath_cebu/presentation/widgets/player_card.dart';
import 'package:footpath_cebu/presentation/widgets/eligibility_badge.dart';
import 'package:footpath_cebu/presentation/widgets/position_picker_sheet.dart';

/// Coach Portal — one player's profile, opened by tapping a card on the squad
/// roster. Shows the FUT card, the six technical attributes, the player's
/// position and status-only academic eligibility, and links to the assessment
/// form.
///
/// Holds the player locally so ratings and the position edited here are
/// reflected on the card as soon as the coach saves.
class PlayerProfileScreen extends ConsumerStatefulWidget {
  const PlayerProfileScreen({
    super.key,
    required this.player,
    required this.profile,
  });

  final Player player;

  /// The signed-in coach, forwarded to the shared bottom navigation.
  final UserProfile profile;

  /// Creates the mutable state used by this view.
  @override
  ConsumerState<PlayerProfileScreen> createState() =>
      _PlayerProfileScreenState();
}

class _PlayerProfileScreenState extends ConsumerState<PlayerProfileScreen> {
  late Player _player = widget.player;

  /// Opens coordinator account details for the displayed player.
  Future<void> _openCoordinatorDetails() async {
    final deletedRole = await Navigator.of(context).push<CoordinatorPersonRole>(
      MaterialPageRoute(
        builder: (_) => CoordinatorPersonDetailsScreen(
          role: CoordinatorPersonRole.player,
          personId: _player.id,
        ),
      ),
    );
    if (deletedRole == CoordinatorPersonRole.player && mounted) {
      Navigator.of(context).pop(deletedRole);
    }
  }

  /// Selects a profile image and submits it through the photo controller.
  Future<void> _pickAndUploadPhoto() async {
    XFile? picked;
    try {
      picked = await ImagePicker().pickImage(
        source: ImageSource.gallery,
        maxWidth: 1600,
        maxHeight: 1600,
        imageQuality: 88,
      );
      if (picked == null || !mounted) return;

      final contentType = _photoContentType(picked);
      if (contentType == null) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(
            content: Text('Only JPEG, PNG, and WebP photos are allowed.'),
          ),
        );
        return;
      }
      final bytes = await picked.readAsBytes();
      if (!mounted) return;
      final updated = await ref
          .read(playerPhotoControllerProvider.notifier)
          .submit(
            _player.id,
            bytes: bytes,
            filename: picked.name,
            contentType: contentType,
          );
      if (!mounted) return;
      if (updated == null) {
        final error = ref.read(playerPhotoControllerProvider).error;
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: Text(
              friendlyErrorMessage(error, 'Could not upload the photo.'),
            ),
          ),
        );
        return;
      }
      setState(() => _player = updated);
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('${_player.name}\'s photo was updated.')),
      );
    } catch (_) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Could not open the selected photo.')),
      );
    }
  }

  /// Determines the image MIME type used when uploading the selected photo.
  String? _photoContentType(XFile file) {
    final declared = file.mimeType?.split(';').first.trim().toLowerCase();
    if (declared == 'image/jpeg' ||
        declared == 'image/png' ||
        declared == 'image/webp') {
      return declared;
    }
    final name = file.name.toLowerCase();
    if (name.endsWith('.jpg') || name.endsWith('.jpeg')) return 'image/jpeg';
    if (name.endsWith('.png')) return 'image/png';
    if (name.endsWith('.webp')) return 'image/webp';
    return null;
  }

  /// Opens coaching assessments for the displayed player.
  Future<void> _openAssessmentHub() async {
    final updated = await Navigator.of(context).push<Player>(
      MaterialPageRoute(
        builder: (_) =>
            CoachAssessmentHubScreen(player: _player, profile: widget.profile),
      ),
    );
    if (updated == null) return;
    setState(() => _player = updated);
    ref.invalidate(squadProvider);
  }

  /// Pick a position, confirm it, then persist it.
  ///
  /// The confirmation names the old and new position: one mis-tap in a
  /// ten-item list would otherwise silently re-label a player.
  Future<void> _editPosition() async {
    final picked = await showPositionPickerSheet(
      context: context,
      playerName: _player.name,
      current: _player.position,
    );
    if (picked == null || !mounted) return;
    if (picked == _player.position) return; // nothing changed

    final previous = _player.position;
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(previous == null ? 'Assign position?' : 'Change position?'),
        content: Text(
          previous == null
              ? '${_player.name} will be assigned '
                    '${picked.labelWithCode}.'
              : '${_player.name} will change from '
                    '${previous.labelWithCode} to ${picked.labelWithCode}.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(context).pop(false),
            child: const Text('Cancel'),
          ),
          FilledButton(
            onPressed: () => Navigator.of(context).pop(true),
            child: Text(previous == null ? 'Assign' : 'Change'),
          ),
        ],
      ),
    );
    if (confirmed != true || !mounted) return;

    final updated = await ref
        .read(playerPositionControllerProvider.notifier)
        .submit(_player.id, picked);
    if (!mounted) return;

    if (updated == null) {
      final error = ref.read(playerPositionControllerProvider).error;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text(
            friendlyErrorMessage(error, 'Could not update the position.'),
          ),
        ),
      );
      return;
    }
    setState(() => _player = updated);
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: Text('${_player.name} is now ${picked.labelWithCode}.'),
      ),
    );
  }

  /// Builds the player profile screen view.
  @override
  Widget build(BuildContext context) {
    final stats = ref.watch(playerStatsProvider(_player.id)).value;
    final cardPlayer = stats?.latest == null
        ? _player
        : _player.copyWith(
            latestPlayerStats: LatestPlayerStats(
              catalog: stats!.catalog,
              assessment: stats.latest!,
            ),
          );
    return Scaffold(
      appBar: AppBar(
        title: const Text('Player Profile'),
        actions: [
          if (widget.profile.isCoordinator)
            IconButton(
              icon: const Icon(Icons.manage_accounts_outlined),
              tooltip: 'Manage player',
              onPressed: _openCoordinatorDetails,
            ),
          // Only a coach can flag a dispute (server-enforced; hiding the
          // action for other roles is UX, not authorisation).
          if (widget.profile.isCoach)
            IconButton(
              icon: const Icon(Icons.flag_outlined),
              tooltip: 'Flag dispute',
              onPressed: () => Navigator.of(context).push(
                MaterialPageRoute(
                  builder: (_) => FlagDisputeScreen(player: _player),
                ),
              ),
            ),
          IconButton(
            icon: const Icon(Icons.share_outlined),
            tooltip: 'Share',
            onPressed: () => ScaffoldMessenger.of(
              context,
            ).showSnackBar(const SnackBar(content: Text('Coming soon.'))),
          ),
        ],
      ),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Center(
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 300),
              child: PlayerCard(
                player: cardPlayer,
                onAssess: widget.profile.isCoach ? _openAssessmentHub : null,
              ),
            ),
          ),
          if (widget.profile.isCoach) ...[
            const SizedBox(height: 12),
            Center(
              child: OutlinedButton.icon(
                key: const Key('upload-player-photo'),
                onPressed: ref.watch(playerPhotoControllerProvider).isLoading
                    ? null
                    : _pickAndUploadPhoto,
                icon: ref.watch(playerPhotoControllerProvider).isLoading
                    ? const SizedBox.square(
                        dimension: 18,
                        child: CircularProgressIndicator(strokeWidth: 2),
                      )
                    : const Icon(Icons.add_a_photo_outlined),
                label: Text(
                  ref.watch(playerPhotoControllerProvider).isLoading
                      ? 'Uploading photo...'
                      : 'Update player photo',
                ),
              ),
            ),
            Text(
              UploadLimits.photoHint,
              style: Theme.of(context).textTheme.bodySmall,
              textAlign: TextAlign.center,
            ),
          ],
          const SizedBox(height: 16),
          _PlayerPositionCard(
            position: _player.position,
            // Only a coach may assign a position; every other role sees the
            // same card without an action. The server must enforce this too —
            // a client-side check is UX, not authorisation.
            onEdit: widget.profile.isCoach ? _editPosition : null,
            isSaving: ref.watch(playerPositionControllerProvider).isLoading,
          ),
          const SizedBox(height: 16),
          _AcademicStandingCard(
            status: _player.eligibility,
            applicable: _player.academicEligibilityApplicable,
            onTap:
                _player.academicEligibilityApplicable &&
                    widget.profile.isCoordinator
                ? () async {
                    final updated = await Navigator.of(context)
                        .push<EligibilityStatus>(
                          MaterialPageRoute(
                            builder: (_) => EligibilityHistoryScreen(
                              playerId: _player.id,
                              playerName: _player.name,
                              canUpdate: true,
                              currentStatus: _player.eligibility,
                            ),
                          ),
                        );
                    if (updated != null && mounted) {
                      setState(
                        () => _player = _player.copyWith(eligibility: updated),
                      );
                    }
                  }
                : null,
          ),
          const SizedBox(height: 16),
          _DevelopmentFeedbackCard(
            assessment: _player.developmentAssessment,
            coachNotes: _player.coachNotes,
          ),
          const SizedBox(height: 16),
          PlayerStatsSummaryCard(
            playerId: _player.id,
            onOpen: () => Navigator.of(context).push(
              MaterialPageRoute(
                builder: (_) => PlayerStatsScreen(
                  playerId: _player.id,
                  playerName: _player.name,
                ),
              ),
            ),
          ),
          const SizedBox(height: 16),
          // Private care-team context. Coaches may report injuries and request
          // recovery updates; the Coordinator confirms posted changes.
          Card(
            margin: EdgeInsets.zero,
            child: ListTile(
              leading: const Icon(Icons.healing_outlined),
              title: const Text('Injury History'),
              subtitle: const Text('Report and track care-team updates'),
              trailing: const Icon(Icons.chevron_right),
              onTap: () => Navigator.of(context).push(
                MaterialPageRoute(
                  builder: (_) => InjuryHistoryScreen(
                    playerId: _player.id,
                    playerName: _player.name,
                  ),
                ),
              ),
            ),
          ),
          const SizedBox(height: 20),
          OutlinedButton.icon(
            onPressed: () => Navigator.of(context).push(
              MaterialPageRoute(
                builder: (_) => PlayerGrowthScreen(
                  playerId: _player.id,
                  playerName: _player.name,
                ),
              ),
            ),
            icon: const Icon(Icons.auto_graph),
            label: const Text('View Categorized Player Growth'),
          ),
          const SizedBox(height: 8),
          OutlinedButton.icon(
            onPressed: () => Navigator.of(context).push(
              MaterialPageRoute(
                builder: (_) => PlayerMatchStatisticsScreen(
                  playerId: _player.id,
                  playerName: _player.name,
                ),
              ),
            ),
            icon: const Icon(Icons.show_chart),
            label: const Text('View Match Performance Trends'),
          ),
          if (widget.profile.isCoach) ...[
            const SizedBox(height: 12),
            FilledButton.icon(
              key: const Key('open-assessment-hub'),
              onPressed: _openAssessmentHub,
              icon: const Icon(Icons.tune),
              label: const Text('Assess Player'),
              style: FilledButton.styleFrom(
                padding: const EdgeInsets.symmetric(vertical: 16),
              ),
            ),
          ],
        ],
      ).inReadingColumn(),
    ).animateScreenEntrance();
  }
}

/// The player's position — read-only for every role except the coach, who can
/// assign it (when unset) or change it.
///
/// An unassigned player is stated plainly rather than shown as a blank or a
/// placeholder code: "not yet assigned" is real information, and it's the
/// prompt for the coach to act after they've evaluated the player.
class _PlayerPositionCard extends StatelessWidget {
  const _PlayerPositionCard({
    required this.position,
    required this.onEdit,
    required this.isSaving,
  });

  final PlayerPosition? position;

  /// Null for non-coach roles, which makes the card view-only.
  final VoidCallback? onEdit;
  final bool isSaving;

  /// Builds the player position card view.
  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final cs = theme.colorScheme;
    final assigned = position != null;
    final accent = assigned ? cs.primary : cs.tertiary;

    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: accent.withValues(alpha: 0.10),
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: accent.withValues(alpha: 0.4)),
      ),
      child: Row(
        children: [
          Container(
            width: 44,
            height: 44,
            alignment: Alignment.center,
            decoration: BoxDecoration(color: accent, shape: BoxShape.circle),
            child: assigned
                ? Text(
                    position!.code,
                    style: TextStyle(
                      color: cs.onPrimary,
                      fontWeight: FontWeight.w800,
                      fontSize: 12,
                    ),
                  )
                : Icon(Icons.help_outline, color: cs.onTertiary, size: 20),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  'Player Position',
                  style: theme.textTheme.titleSmall?.copyWith(
                    color: accent,
                    fontWeight: FontWeight.bold,
                  ),
                ),
                const SizedBox(height: 2),
                Text(
                  assigned ? position!.labelWithCode : 'Not yet assigned',
                  style: theme.textTheme.bodyMedium?.copyWith(
                    fontWeight: FontWeight.w600,
                  ),
                ),
                const SizedBox(height: 2),
                Text(
                  assigned
                      ? 'Set by the coach'
                      : 'The coach assigns this after evaluating the player.',
                  style: theme.textTheme.bodySmall?.copyWith(
                    color: cs.onSurfaceVariant,
                  ),
                ),
              ],
            ),
          ),
          if (onEdit != null) ...[
            const SizedBox(width: 8),
            isSaving
                ? const SizedBox(
                    width: 20,
                    height: 20,
                    child: CircularProgressIndicator(strokeWidth: 2),
                  )
                : assigned
                ? TextButton(onPressed: onEdit, child: const Text('Change'))
                : FilledButton.tonal(
                    onPressed: onEdit,
                    child: const Text('Assign'),
                  ),
          ],
        ],
      ),
    );
  }
}

/// The coach's standing written evaluation, saved with the assessment.
///
/// Always rendered, even with no note yet: an empty state tells the coach the
/// evaluation exists and is theirs to fill, where a hidden card would read as a
/// missing feature.
class _DevelopmentFeedbackCard extends StatelessWidget {
  const _DevelopmentFeedbackCard({
    required this.assessment,
    required this.coachNotes,
  });

  final CurrentDevelopmentAssessment? assessment;
  final String coachNotes;

  /// Builds the development feedback card view.
  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Card(
      margin: EdgeInsets.zero,
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Icon(
                  Icons.psychology_alt_outlined,
                  size: 18,
                  color: theme.colorScheme.primary,
                ),
                const SizedBox(width: 8),
                Text(
                  'Development feedback',
                  style: theme.textTheme.titleSmall?.copyWith(
                    color: theme.colorScheme.primary,
                    fontWeight: FontWeight.bold,
                  ),
                ),
              ],
            ),
            const SizedBox(height: 10),
            if (assessment == null)
              const Text(
                'No development assessment yet. Legacy ratings remain available in Player Growth history.',
              )
            else ...[
              _FeedbackSection(
                icon: Icons.star_outline,
                label: 'Observed strength',
                value: assessment!.strengths,
              ),
              const SizedBox(height: 12),
              _FeedbackSection(
                icon: Icons.flag_outlined,
                label: 'Next development target',
                value: assessment!.developmentTargets,
              ),
              if (coachNotes.trim().isNotEmpty) ...[
                const SizedBox(height: 12),
                _FeedbackSection(
                  icon: Icons.notes_outlined,
                  label: 'Additional coach notes',
                  value: coachNotes,
                ),
              ],
            ],
          ],
        ),
      ),
    );
  }
}

class _FeedbackSection extends StatelessWidget {
  const _FeedbackSection({
    required this.icon,
    required this.label,
    required this.value,
  });

  final IconData icon;
  final String label;
  final String value;

  /// Builds the feedback section view.
  @override
  Widget build(BuildContext context) => Row(
    crossAxisAlignment: CrossAxisAlignment.start,
    children: [
      Icon(icon, size: 18),
      const SizedBox(width: 8),
      Expanded(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(label, style: const TextStyle(fontWeight: FontWeight.w700)),
            Text(value),
          ],
        ),
      ),
    ],
  );
}

/// The academic gate is read-only for coaches; school-club Coordinators may
/// open its history and record an approved eligibility decision.
class _AcademicStandingCard extends StatelessWidget {
  const _AcademicStandingCard({
    required this.status,
    required this.applicable,
    this.onTap,
  });

  final EligibilityStatus status;
  final bool applicable;
  final VoidCallback? onTap;

  /// Builds the academic standing card view.
  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final color = applicable ? eligibilityColor(status) : AppColors.muted;
    return InkWell(
      onTap: onTap,
      borderRadius: BorderRadius.circular(12),
      child: Container(
        padding: const EdgeInsets.all(16),
        decoration: BoxDecoration(
          color: color.withValues(alpha: 0.10),
          borderRadius: BorderRadius.circular(12),
          border: Border.all(color: color.withValues(alpha: 0.4)),
        ),
        child: Row(
          children: [
            Container(
              padding: const EdgeInsets.all(10),
              decoration: BoxDecoration(color: color, shape: BoxShape.circle),
              child: const Icon(
                Icons.school_outlined,
                color: Colors.white,
                size: 18,
              ),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    'Academic Eligibility',
                    style: theme.textTheme.titleSmall?.copyWith(
                      color: color,
                      fontWeight: FontWeight.bold,
                    ),
                  ),
                  const SizedBox(height: 2),
                  Text(
                    applicable
                        ? eligibilityStatusMessage(status)
                        : 'Not applicable to an Independent club',
                    style: theme.textTheme.bodySmall,
                  ),
                ],
              ),
            ),
            if (onTap != null) ...[
              const SizedBox(width: 8),
              Text(
                'Manage',
                style: theme.textTheme.labelLarge?.copyWith(
                  color: color,
                  fontWeight: FontWeight.bold,
                ),
              ),
              Icon(Icons.chevron_right, color: color),
            ],
          ],
        ),
      ),
    );
  }
}
