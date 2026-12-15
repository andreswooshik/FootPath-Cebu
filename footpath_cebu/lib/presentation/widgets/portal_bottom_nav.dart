import 'package:flutter/material.dart';

import 'package:footpath_cebu/presentation/widgets/role_navigation.dart';

const _portalDestinations = [
  (Icons.dashboard_outlined, 'Dashboard'),
  (Icons.event_note_outlined, 'Schedule'),
  (Icons.trending_up_outlined, 'Progress'),
  (Icons.person_outline, 'Profile'),
];

class PortalBottomNav extends RoleBar {
  const PortalBottomNav({
    super.key,
    required super.selectedIndex,
    required super.onDestinationSelected,
  }) : super(destinations: _portalDestinations);
}

class PortalNavigationRail extends RoleRail {
  const PortalNavigationRail({
    super.key,
    required super.selectedIndex,
    required super.onDestinationSelected,
    super.extended,
  }) : super(destinations: _portalDestinations);
}
