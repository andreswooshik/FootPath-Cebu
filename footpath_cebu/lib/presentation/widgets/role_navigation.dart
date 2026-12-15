import 'package:flutter/material.dart';

import 'package:footpath_cebu/presentation/theme/app_theme.dart';

typedef RoleDestination = (IconData, String);

/// The shell owns tab state. Role wrappers only declare the destinations.
class RoleBar extends StatelessWidget {
  const RoleBar({
    super.key,
    required this.destinations,
    required this.selectedIndex,
    required this.onDestinationSelected,
  });
  final List<RoleDestination> destinations;
  final int selectedIndex;
  final ValueChanged<int> onDestinationSelected;

  @override
  Widget build(BuildContext context) {
    final narrow = MediaQuery.sizeOf(context).width / destinations.length < 76;
    return DecoratedBox(
      decoration: const BoxDecoration(
        color: Colors.white,
        border: Border(top: BorderSide(color: AppColors.line)),
      ),
      child: NavigationBarTheme(
        data: NavigationBarThemeData(
          backgroundColor: Colors.transparent,
          surfaceTintColor: Colors.transparent,
          elevation: 0,
          height: 72,
          indicatorColor: AppColors.tealLight,
          indicatorShape: AppLayout.control,
          iconTheme: WidgetStateProperty.resolveWith(
            (states) => IconThemeData(
              color: states.contains(WidgetState.selected)
                  ? AppColors.tealDark
                  : AppColors.muted,
            ),
          ),
          labelTextStyle: WidgetStateProperty.resolveWith((states) {
            final selected = states.contains(WidgetState.selected);
            return TextStyle(
              fontSize: narrow ? 11 : 12,
              color: selected ? AppColors.tealDark : AppColors.muted,
              fontWeight: selected ? FontWeight.w700 : FontWeight.w500,
            );
          }),
        ),
        child: NavigationBar(
          selectedIndex: selectedIndex,
          onDestinationSelected: onDestinationSelected,
          destinations: [
            for (final (icon, label) in destinations)
              NavigationDestination(icon: Icon(icon), label: label),
          ],
        ),
      ),
    );
  }
}

class RoleRail extends StatelessWidget {
  const RoleRail({
    super.key,
    required this.destinations,
    required this.selectedIndex,
    required this.onDestinationSelected,
    this.extended = false,
  });
  final List<RoleDestination> destinations;
  final int selectedIndex;
  final ValueChanged<int> onDestinationSelected;
  final bool extended;

  @override
  Widget build(BuildContext context) => NavigationRail(
    extended: extended,
    scrollable: true,
    leadingAtTop: false,
    backgroundColor: AppColors.forest,
    minExtendedWidth: 224,
    useIndicator: true,
    indicatorColor: AppColors.teal,
    indicatorShape: AppLayout.control,
    selectedIconTheme: const IconThemeData(color: AppColors.lime),
    unselectedIconTheme: const IconThemeData(color: Color(0xFFCBDED8)),
    selectedLabelTextStyle: const TextStyle(
      color: Colors.white,
      fontWeight: FontWeight.w700,
    ),
    unselectedLabelTextStyle: const TextStyle(color: Color(0xFFCBDED8)),
    leading: Padding(
      padding: const EdgeInsets.symmetric(vertical: 24),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          const Icon(Icons.sports_soccer, size: 30, color: AppColors.lime),
          if (extended) ...[
            const SizedBox(width: 10),
            Text(
              'FootPath',
              style: Theme.of(
                context,
              ).textTheme.titleLarge?.copyWith(color: Colors.white),
            ),
          ],
        ],
      ),
    ),
    selectedIndex: selectedIndex,
    onDestinationSelected: onDestinationSelected,
    labelType: extended
        ? NavigationRailLabelType.none
        : NavigationRailLabelType.all,
    destinations: [
      for (final (icon, label) in destinations)
        NavigationRailDestination(icon: Icon(icon), label: Text(label)),
    ],
  );
}
