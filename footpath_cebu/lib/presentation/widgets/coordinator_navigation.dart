import 'package:flutter/material.dart';

import 'package:footpath_cebu/presentation/widgets/role_navigation.dart';

const _coordinatorDestinations = [
  (Icons.home_outlined, 'Home'),
  (Icons.groups_outlined, 'People'),
  (Icons.event_note_outlined, 'Schedule'),
  (Icons.assignment_turned_in_outlined, 'Operations'),
  (Icons.person_outline, 'Profile'),
];

class CoordinatorBottomNav extends RoleBar {
  const CoordinatorBottomNav({
    super.key,
    required super.selectedIndex,
    required super.onDestinationSelected,
  }) : super(destinations: _coordinatorDestinations);
}

class CoordinatorNavigationRail extends RoleRail {
  const CoordinatorNavigationRail({
    super.key,
    required super.selectedIndex,
    required super.onDestinationSelected,
    super.extended,
  }) : super(destinations: _coordinatorDestinations);
}
