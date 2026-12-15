import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_svg/flutter_svg.dart';
import 'package:footpath_cebu/presentation/theme/app_theme.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import 'package:footpath_cebu/core/di/providers.dart';
import 'package:footpath_cebu/core/theme/app_motion.dart';
import 'package:footpath_cebu/presentation/providers/auth_controllers.dart';
import 'package:footpath_cebu/presentation/screens/club_registration_screen.dart';
import 'package:footpath_cebu/presentation/screens/home_screen.dart';

/// UI-only view for login. All business logic is in [LoginController]; the
/// text controllers live here because they are View concerns (widget input
/// plumbing), not state the controller reasons about.
class LoginScreen extends ConsumerStatefulWidget {
  const LoginScreen({super.key});

  /// Creates the mutable state used by this view.
  @override
  ConsumerState<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends ConsumerState<LoginScreen> {
  final _emailController = TextEditingController();
  final _passwordController = TextEditingController();

  /// Releases resources owned by this view when it leaves the widget tree.
  @override
  void dispose() {
    _emailController.dispose();
    _passwordController.dispose();
    super.dispose();
  }

  /// Signs in, starts device registration and attendance sync, then opens the
  /// home screen.
  Future<void> _handleSignIn() async {
    final profile = await ref
        .read(loginControllerProvider.notifier)
        .signIn(
          email: _emailController.text.trim(),
          password: _passwordController.text,
        );
    if (!mounted) return;
    if (profile != null) {
      // Register this device for push notifications (best-effort, fire and
      // forget — never blocks navigation or fails the login).
      unawaited(ref.read(registerDeviceProvider)());
      // Begin draining any offline-queued attendance when connectivity
      // allows (no-op in mock mode).
      ref.read(attendanceSyncServiceProvider)?.start();
      Navigator.of(context).pushReplacement(
        MaterialPageRoute(builder: (_) => HomeScreen(profile: profile)),
      );
    }
  }

  /// Requests a password-reset email and shows confirmation when sent.
  Future<void> _handleForgotPassword() async {
    final email = _emailController.text.trim();
    final sent = await ref
        .read(loginControllerProvider.notifier)
        .sendResetEmail(email);
    if (!mounted) return;
    if (sent) {
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Password reset email sent to $email.')),
      );
    }
  }

  /// Opens the application form for a new club coordinator.
  void _openClubRegistration() {
    Navigator.of(context).push(
      MaterialPageRoute<void>(builder: (_) => const ClubRegistrationScreen()),
    );
  }

  /// Builds the login screen view.
  @override
  Widget build(BuildContext context) {
    final state = ref.watch(loginControllerProvider);
    final busy = state.isLoading || state.isSendingReset;
    final theme = Theme.of(context);
    final form = AutofillGroup(
      child: ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: 396),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Semantics(
              header: true,
              child: Text(
                'Welcome back',
                style: theme.textTheme.headlineMedium,
              ),
            ),
            const SizedBox(height: 6),
            Text(
              'Sign in with your club account.',
              style: theme.textTheme.bodyMedium?.copyWith(
                color: AppColors.muted,
              ),
            ),
            const SizedBox(height: AppLayout.section),
            TextField(
              controller: _emailController,
              keyboardType: TextInputType.emailAddress,
              autocorrect: false,
              autofillHints: const [
                AutofillHints.email,
                AutofillHints.username,
              ],
              textInputAction: TextInputAction.next,
              decoration: const InputDecoration(
                labelText: 'Email',
                prefixIcon: Icon(Icons.alternate_email_rounded),
              ),
            ),
            const SizedBox(height: 16),
            TextField(
              controller: _passwordController,
              obscureText: !state.showPassword,
              autofillHints: const [AutofillHints.password],
              textInputAction: TextInputAction.done,
              onSubmitted: (_) => busy ? null : _handleSignIn(),
              decoration: InputDecoration(
                labelText: 'Password',
                prefixIcon: const Icon(Icons.lock_outline_rounded),
                suffixIcon: IconButton(
                  tooltip: state.showPassword
                      ? 'Hide password'
                      : 'Show password',
                  icon: Icon(
                    state.showPassword
                        ? Icons.visibility
                        : Icons.visibility_off,
                  ),
                  onPressed: ref
                      .read(loginControllerProvider.notifier)
                      .togglePasswordVisibility,
                ),
              ),
            ),
            Align(
              alignment: Alignment.centerRight,
              child: TextButton(
                onPressed: busy ? null : _handleForgotPassword,
                child: state.isSendingReset
                    ? const SizedBox(
                        height: 16,
                        width: 16,
                        child: CircularProgressIndicator(strokeWidth: 2),
                      )
                    : const Text('Forgot password?'),
              ),
            ),
            if (state.error != null) ...[
              const SizedBox(height: 8),
              Semantics(
                liveRegion: true,
                child: Container(
                  padding: const EdgeInsets.all(12),
                  decoration: BoxDecoration(
                    color: theme.colorScheme.errorContainer,
                    borderRadius: BorderRadius.circular(10),
                  ),
                  child: Text(
                    state.error!,
                    textAlign: TextAlign.center,
                    style: TextStyle(
                      color: Theme.of(context).colorScheme.error,
                    ),
                  ),
                ),
              ),
            ],
            const SizedBox(height: 12),
            FilledButton(
              onPressed: busy ? null : _handleSignIn,
              child: state.isLoading
                  ? const SizedBox(
                      height: 20,
                      width: 20,
                      child: CircularProgressIndicator(strokeWidth: 2),
                    )
                  : const Text('Sign In'),
            ),
            const SizedBox(height: 20),
            Divider(color: AppColors.line),
            const SizedBox(height: 8),

            Center(
              child: TextButton.icon(
                key: const Key('register-club-link'),
                onPressed: busy ? null : _openClubRegistration,
                icon: const Icon(Icons.add_business_outlined),
                label: const Text('Register your club'),
              ),
            ),
            Text(
              'For new club coordinators only.',
              textAlign: TextAlign.center,
              style: Theme.of(context).textTheme.bodySmall,
            ),
          ],
        ),
      ),
    );
    return Scaffold(
      backgroundColor: Colors.white,
      body: LayoutBuilder(
        builder: (context, constraints) {
          final wide =
              constraints.maxWidth >= 880 && constraints.maxHeight >= 520;
          final fields = SafeArea(
            top: wide,
            child: Padding(
              padding: EdgeInsets.symmetric(
                horizontal: wide ? 40 : 22,
                vertical: wide ? 48 : 24,
              ),
              child: form,
            ),
          );
          if (wide) {
            return Row(
              children: [
                const Expanded(child: _PitchBanner(wide: true)),
                Expanded(
                  child: Center(
                    child: SingleChildScrollView(
                      keyboardDismissBehavior:
                          ScrollViewKeyboardDismissBehavior.onDrag,
                      child: fields,
                    ),
                  ),
                ),
              ],
            );
          }
          return SingleChildScrollView(
            keyboardDismissBehavior: ScrollViewKeyboardDismissBehavior.onDrag,
            child: Column(children: [const _PitchBanner(wide: false), fields]),
          );
        },
      ),
    ).animateScreenEntrance();
  }
}

/// Keep the masthead in the scroll view on phones so the keyboard never
/// competes for space with the illustration.
class _PitchBanner extends StatelessWidget {
  const _PitchBanner({required this.wide});
  final bool wide;

  @override
  Widget build(BuildContext context) {
    final compact = MediaQuery.sizeOf(context).height < 640;
    final brand = SafeArea(
      bottom: false,
      child: Padding(
        padding: EdgeInsets.fromLTRB(24, wide ? 48 : 24, 24, compact ? 20 : 0),
        child: Wrap(
          alignment: WrapAlignment.center,
          crossAxisAlignment: WrapCrossAlignment.center,
          spacing: 10,
          children: [
            const Icon(Icons.sports_soccer, color: AppColors.lime, size: 32),
            Text(
              'FootPath Cebu',
              textAlign: TextAlign.center,
              style: TextStyle(
                color: Colors.white,
                fontSize: wide ? 29 : 22,
                fontWeight: FontWeight.w800,
                letterSpacing: -0.7,
              ),
            ),
          ],
        ),
      ),
    );
    final pitch = SvgPicture.asset(
      'assets/cebu_pitch.svg',
      excludeFromSemantics: true,
      width: double.infinity,
      fit: BoxFit.cover,
      alignment: Alignment.bottomCenter,
    );
    return ColoredBox(
      color: AppColors.forest,
      child: SizedBox(
        width: double.infinity,
        child: Column(
          mainAxisSize: wide ? MainAxisSize.max : MainAxisSize.min,
          children: [
            if (wide) const Spacer(),
            brand,
            if (wide) ...[
              const Spacer(),
              Flexible(
                flex: 5,
                child: LayoutBuilder(
                  builder: (_, box) => Align(
                    alignment: Alignment.bottomCenter,
                    child: SizedBox(
                      height: (box.maxWidth * 352 / 640).clamp(
                        0,
                        box.maxHeight,
                      ),
                      width: double.infinity,
                      child: pitch,
                    ),
                  ),
                ),
              ),
            ] else if (!compact)
              SizedBox(
                height: (MediaQuery.sizeOf(context).width * 352 / 640).clamp(
                  0,
                  272,
                ),
                child: pitch,
              ),
          ],
        ),
      ),
    );
  }
}
