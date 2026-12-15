import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import 'package:footpath_cebu/core/di/providers.dart';
import 'package:footpath_cebu/core/theme/app_motion.dart';
import 'package:footpath_cebu/domain/entities/user_profile.dart';
import 'package:footpath_cebu/presentation/screens/home_screen.dart';
import 'package:footpath_cebu/presentation/screens/login_screen.dart';
import 'package:footpath_cebu/presentation/theme/app_theme.dart';

/// Restores the identity-provider session before deciding whether to show the
/// login form or the role-specific home screen. Firebase keeps its session in
/// local device storage, so closing and reopening the app does not sign the
/// user out.
class SessionBootstrapScreen extends ConsumerStatefulWidget {
  const SessionBootstrapScreen({super.key});

  /// Creates the mutable state used by this view.
  @override
  ConsumerState<SessionBootstrapScreen> createState() =>
      _SessionBootstrapScreenState();
}

class _SessionBootstrapScreenState
    extends ConsumerState<SessionBootstrapScreen> {
  UserProfile? _profile;
  String? _error;
  bool _showLogin = false;
  bool _restoring = true;

  /// Initializes the local state when this view first enters the widget tree.
  @override
  void initState() {
    super.initState();
    unawaited(_restore());
  }

  /// Restores the signed-in session and routes to the appropriate starting
  /// screen.
  Future<void> _restore() async {
    try {
      final profile = await ref.read(restoreSessionProvider)();
      if (!mounted) return;
      if (profile != null) {
        // Match the normal login side effects for a restored session.
        unawaited(ref.read(registerDeviceProvider)());
        ref.read(attendanceSyncServiceProvider)?.start();
      }
      setState(() {
        _profile = profile;
        _restoring = false;
      });
    } catch (error) {
      if (mounted) {
        setState(() {
          _error = error.toString();
          _restoring = false;
        });
      }
    }
  }

  /// Builds the session bootstrap screen view.
  @override
  Widget build(BuildContext context) {
    if (_profile != null) return HomeScreen(profile: _profile!);
    if (_showLogin || (!_restoring && _error == null && _profile == null)) {
      return const LoginScreen();
    }
    if (_error != null) {
      return _RestoreErrorScreen(
        message: _error!,
        onContinue: () => setState(() => _showLogin = true),
      );
    }
    return const Scaffold(
      backgroundColor: AppColors.forest,
      body: _SessionMessage(
        children: [
          Icon(Icons.sports_soccer, size: 48, color: AppColors.lime),
          SizedBox(height: 16),
          Text(
            'FootPath Cebu',
            style: TextStyle(
              color: Colors.white,
              fontSize: 24,
              fontWeight: FontWeight.bold,
            ),
          ),
          SizedBox(height: 24),
          LinearProgressIndicator(
            color: AppColors.lime,
            backgroundColor: Colors.white24,
          ),
          SizedBox(height: 16),
          Text(
            'Restoring your session...',
            style: TextStyle(color: Colors.white),
          ),
        ],
      ),
    ).animateScreenEntrance();
  }
}

class _SessionMessage extends StatelessWidget {
  const _SessionMessage({required this.children});

  final List<Widget> children;

  @override
  Widget build(BuildContext context) => SafeArea(
    child: Center(
      child: ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: 400),
        child: SingleChildScrollView(
          padding: const EdgeInsets.all(24),
          child: Semantics(
            liveRegion: true,
            child: DefaultTextStyle.merge(
              textAlign: TextAlign.center,
              child: Column(mainAxisSize: MainAxisSize.min, children: children),
            ),
          ),
        ),
      ),
    ),
  );
}

class _RestoreErrorScreen extends StatelessWidget {
  const _RestoreErrorScreen({required this.message, required this.onContinue});

  final String message;
  final VoidCallback onContinue;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Scaffold(
      body: _SessionMessage(
        children: [
          Icon(
            Icons.cloud_off_outlined,
            size: 48,
            color: theme.colorScheme.error,
          ),
          const SizedBox(height: 16),
          Text(
            'We could not restore your session.',
            style: theme.textTheme.titleLarge,
          ),
          const SizedBox(height: 8),
          Text(message),
          const SizedBox(height: 24),
          FilledButton(
            onPressed: onContinue,
            child: const Text(
              'Continue to sign in',
              textAlign: TextAlign.center,
            ),
          ),
        ],
      ),
    ).animateScreenEntrance();
  }
}
