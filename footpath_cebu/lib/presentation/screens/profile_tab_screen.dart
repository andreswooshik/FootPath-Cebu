import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:image_picker/image_picker.dart';

import 'package:footpath_cebu/domain/entities/upload_limits.dart';
import 'package:footpath_cebu/presentation/widgets/responsive_content.dart';
import 'package:footpath_cebu/core/di/providers.dart';
import 'package:footpath_cebu/core/theme/app_motion.dart';
import 'package:footpath_cebu/domain/entities/age_tier.dart';
import 'package:footpath_cebu/domain/entities/player.dart';
import 'package:footpath_cebu/domain/entities/player_position.dart';
import 'package:footpath_cebu/presentation/screens/change_password_screen.dart';
import 'package:footpath_cebu/presentation/screens/guardian_privacy_pin_selection_screen.dart';
import 'package:footpath_cebu/presentation/screens/login_screen.dart';
import 'package:footpath_cebu/presentation/screens/player_privacy_pin_screen.dart';
import 'package:footpath_cebu/presentation/providers/player_privacy_pin_providers.dart';
import 'package:footpath_cebu/presentation/providers/player_photo_controller.dart';
import 'package:footpath_cebu/presentation/providers/error_text.dart';
import 'package:footpath_cebu/presentation/widgets/eligibility_badge.dart';
import 'package:footpath_cebu/presentation/widgets/player_privacy_gate.dart';
import 'package:footpath_cebu/presentation/widgets/sign_out_confirmation.dart';

/// Profile tab — one player's avatar, attributes, and a log-out action.
/// Shared by the Player portal (viewing themselves) and the Guardian portal
/// (viewing their linked child) — [player] is resolved by whichever
/// dashboard hosts this screen.
class ProfileTabScreen extends ConsumerWidget {
  const ProfileTabScreen({
    super.key,
    required this.player,
    this.isGuardian = false,
    this.showGuardianPlayerDetails = false,
  });

  final Player player;
  final bool isGuardian;
  final bool showGuardianPlayerDetails;

  /// Selects and uploads a photo for the signed-in account.
  Future<void> _pickAndUploadOwnPhoto(
    BuildContext context,
    WidgetRef ref,
  ) async {
    try {
      final picked = await ImagePicker().pickImage(
        source: ImageSource.gallery,
        maxWidth: 1600,
        maxHeight: 1600,
        imageQuality: 88,
      );
      if (picked == null || !context.mounted) return;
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
      if (!context.mounted) return;
      final updated = await ref
          .read(playerPhotoControllerProvider.notifier)
          .submit(
            player.id,
            bytes: bytes,
            filename: picked.name,
            contentType: contentType,
          );
      if (!context.mounted) return;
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
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Your profile photo was updated.')),
      );
    } catch (_) {
      if (!context.mounted) return;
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

  /// Runs the sign-out flow and returns to login when it completes.
  Future<void> _signOut(BuildContext context, WidgetRef ref) async {
    if (!await confirmSignOut(context) || !context.mounted) return;
    ref.read(privacyUnlockedPlayersProvider.notifier).clear();
    await ref.read(unregisterDeviceProvider)();
    await ref.read(signOutProvider)();
    if (!context.mounted) return;
    Navigator.of(context).pushAndRemoveUntil(
      MaterialPageRoute(builder: (_) => const LoginScreen()),
      (route) => false,
    );
  }

  /// Builds the guardian body section for this view.
  Widget _guardianBody(BuildContext context, WidgetRef ref) {
    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        const Icon(Icons.family_restroom_outlined, size: 56),
        const SizedBox(height: 12),
        Text(
          'Guardian account',
          style: Theme.of(context).textTheme.headlineSmall,
          textAlign: TextAlign.center,
        ),
        const SizedBox(height: 8),
        const Text(
          'Manage your household access without opening a player profile.',
          textAlign: TextAlign.center,
        ),
        const SizedBox(height: 24),
        _PrivacyPinCard(player: player, isGuardian: true),
        const SizedBox(height: 24),
        Text('Account', style: Theme.of(context).textTheme.titleMedium),
        const SizedBox(height: 8),
        Card(
          child: ListTile(
            leading: const Icon(Icons.lock_reset_outlined),
            title: const Text('Change password'),
            subtitle: const Text('Requires your current password'),
            trailing: const Icon(Icons.chevron_right),
            onTap: () => Navigator.of(context).push(
              MaterialPageRoute(builder: (_) => const ChangePasswordScreen()),
            ),
          ),
        ),
        const SizedBox(height: 12),
        SizedBox(
          width: double.infinity,
          child: OutlinedButton.icon(
            onPressed: () => _signOut(context, ref),
            icon: const Icon(Icons.logout),
            label: const Text('Log out'),
          ),
        ),
      ],
    );
  }

  /// Builds the profile tab screen view.
  @override
  Widget build(BuildContext context, WidgetRef ref) {
    return Scaffold(
      appBar: AppBar(
        automaticallyImplyLeading: false,
        title: const Text('Profile'),
      ),
      body:
          (isGuardian && !showGuardianPlayerDetails
                  ? _guardianBody(context, ref)
                  : PlayerPrivacyGate(
                      player: player,
                      isGuardian: isGuardian,
                      child: ListView(
                        padding: const EdgeInsets.all(16),
                        children: [
                          Center(
                            child: Column(
                              children: [
                                _PlayerAvatar(player: player),
                                if (!isGuardian) ...[
                                  const SizedBox(height: 8),
                                  TextButton.icon(
                                    key: const Key('upload-own-player-photo'),
                                    onPressed:
                                        ref
                                            .watch(
                                              playerPhotoControllerProvider,
                                            )
                                            .isLoading
                                        ? null
                                        : () => _pickAndUploadOwnPhoto(
                                            context,
                                            ref,
                                          ),
                                    icon:
                                        ref
                                            .watch(
                                              playerPhotoControllerProvider,
                                            )
                                            .isLoading
                                        ? const SizedBox.square(
                                            dimension: 16,
                                            child: CircularProgressIndicator(
                                              strokeWidth: 2,
                                            ),
                                          )
                                        : const Icon(
                                            Icons.add_a_photo_outlined,
                                          ),
                                    label: Text(
                                      ref
                                              .watch(
                                                playerPhotoControllerProvider,
                                              )
                                              .isLoading
                                          ? 'Uploading photo...'
                                          : 'Update profile photo',
                                    ),
                                  ),
                                  Text(
                                    UploadLimits.photoHint,
                                    style: Theme.of(
                                      context,
                                    ).textTheme.bodySmall,
                                    textAlign: TextAlign.center,
                                  ),
                                ],
                                const SizedBox(height: 12),
                                Text(
                                  player.name,
                                  style: Theme.of(
                                    context,
                                  ).textTheme.headlineSmall,
                                ),
                                Text(
                                  '${player.position?.labelWithCode ?? 'No position'} · '
                                  '${player.ageTier.label}',
                                  style: Theme.of(context).textTheme.bodyMedium,
                                ),
                                const SizedBox(height: 8),
                                EligibilityBadge(
                                  status: player.eligibility,
                                  applicable:
                                      player.academicEligibilityApplicable,
                                ),
                              ],
                            ),
                          ),
                          const SizedBox(height: 24),
                          Text(
                            'Development assessment',
                            style: Theme.of(context).textTheme.titleMedium,
                          ),
                          const SizedBox(height: 8),
                          Card(
                            child: Padding(
                              padding: const EdgeInsets.all(16),
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: player.developmentAssessment == null
                                    ? const [
                                        Text(
                                          'No development assessment yet. Your coach will record Technical, Tactical, Physical, Mental, and Social/Values observations here.',
                                        ),
                                      ]
                                    : [
                                        _developmentRow(
                                          'Technical',
                                          player
                                              .developmentAssessment!
                                              .domainScores['technical'],
                                        ),
                                        _developmentRow(
                                          'Tactical',
                                          player
                                              .developmentAssessment!
                                              .domainScores['tactical'],
                                        ),
                                        _developmentRow(
                                          'Physical',
                                          player
                                              .developmentAssessment!
                                              .domainScores['physical'],
                                        ),
                                        _developmentRow(
                                          'Mental',
                                          player
                                              .developmentAssessment!
                                              .domainScores['mental'],
                                        ),
                                        _developmentRow(
                                          'Social / Values',
                                          player
                                              .developmentAssessment!
                                              .domainScores['socialValues'],
                                        ),
                                        const Divider(height: 24),
                                        Text(
                                          'Observed strength',
                                          style: Theme.of(
                                            context,
                                          ).textTheme.titleSmall,
                                        ),
                                        Text(
                                          player
                                              .developmentAssessment!
                                              .strengths,
                                        ),
                                        const SizedBox(height: 12),
                                        Text(
                                          'Next development target',
                                          style: Theme.of(
                                            context,
                                          ).textTheme.titleSmall,
                                        ),
                                        Text(
                                          player
                                              .developmentAssessment!
                                              .developmentTargets,
                                        ),
                                        if (player.coachNotes
                                            .trim()
                                            .isNotEmpty) ...[
                                          const SizedBox(height: 12),
                                          Text(
                                            'Additional coach notes',
                                            style: Theme.of(
                                              context,
                                            ).textTheme.titleSmall,
                                          ),
                                          Text(player.coachNotes),
                                        ],
                                      ],
                              ),
                            ),
                          ),
                          const SizedBox(height: 24),
                          _PrivacyPinCard(
                            player: player,
                            isGuardian: isGuardian,
                          ),
                          const SizedBox(height: 24),
                          Text(
                            'Account',
                            style: Theme.of(context).textTheme.titleMedium,
                          ),
                          const SizedBox(height: 8),
                          // Acts on whoever is signed in (player or guardian), like Log out
                          // below — not on the viewed player.
                          Card(
                            child: ListTile(
                              leading: const Icon(Icons.lock_reset_outlined),
                              title: const Text('Change password'),
                              subtitle: const Text(
                                'Requires your current password',
                              ),
                              trailing: const Icon(Icons.chevron_right),
                              onTap: () => Navigator.of(context).push(
                                MaterialPageRoute(
                                  builder: (_) => const ChangePasswordScreen(),
                                ),
                              ),
                            ),
                          ),
                          const SizedBox(height: 12),
                          SizedBox(
                            width: double.infinity,
                            child: OutlinedButton.icon(
                              onPressed: () => _signOut(context, ref),
                              icon: const Icon(Icons.logout),
                              label: const Text('Log out'),
                            ),
                          ),
                        ],
                      ),
                    ))
              .inReadingColumn(),
    ).animateScreenEntrance();
  }

  /// Builds the development row section for this view.
  Widget _developmentRow(String label, double? value) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 6),
      child: Row(
        children: [
          SizedBox(width: 120, child: Text(label)),
          Expanded(
            child: ClipRRect(
              borderRadius: BorderRadius.circular(4),
              child: LinearProgressIndicator(
                value: value == null ? 0 : value / 5,
                minHeight: 8,
              ),
            ),
          ),
          const SizedBox(width: 8),
          SizedBox(
            width: 28,
            child: Text(
              value?.toStringAsFixed(1) ?? '—',
              textAlign: TextAlign.end,
            ),
          ),
        ],
      ),
    );
  }
}

class _PlayerAvatar extends StatelessWidget {
  const _PlayerAvatar({required this.player});

  final Player player;

  /// Builds the player avatar view.
  @override
  Widget build(BuildContext context) {
    final url = player.photoUrl;
    if (url == null || url.isEmpty) {
      return const CircleAvatar(
        radius: 40,
        child: Icon(Icons.person, size: 40),
      );
    }
    return ClipOval(
      child: Image.network(
        url,
        width: 80,
        height: 80,
        fit: BoxFit.cover,
        cacheWidth: 240,
        errorBuilder: (_, _, _) =>
            const CircleAvatar(radius: 40, child: Icon(Icons.person, size: 40)),
      ),
    );
  }
}

class _PrivacyPinCard extends ConsumerWidget {
  const _PrivacyPinCard({required this.player, required this.isGuardian});

  final Player player;
  final bool isGuardian;

  /// Builds the privacy pin card view.
  @override
  Widget build(BuildContext context, WidgetRef ref) {
    return MotionPress(
      child: Card(
        child: ListTile(
          leading: const Icon(Icons.lock_outline),
          title: Text(isGuardian ? 'Player privacy PIN' : 'Privacy PIN'),
          subtitle: Text(
            isGuardian
                ? 'Select a player to create or reset their PIN'
                : 'Create or change your 4–6 digit PIN',
          ),
          trailing: const Icon(Icons.chevron_right),
          onTap: () {
            Navigator.of(context).push(
              MaterialPageRoute(
                builder: (_) => isGuardian
                    ? const GuardianPrivacyPinSelectionScreen()
                    : PlayerPrivacyPinScreen(player: player),
              ),
            );
          },
        ),
      ),
    );
  }
}
