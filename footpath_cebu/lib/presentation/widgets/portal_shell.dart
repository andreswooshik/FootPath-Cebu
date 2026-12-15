import 'package:flutter/material.dart';

import 'package:footpath_cebu/presentation/theme/app_theme.dart';

/// A tab shell for the role portals.
///
/// The tab pages stay mounted in an [IndexedStack], so scroll positions and
/// in-progress tab state survive a destination change.
class PortalShell extends StatefulWidget {
  const PortalShell({
    super.key,
    required this.pages,
    required this.navigationBarBuilder,
    this.navigationRailBuilder,
    this.showNavigation = true,
    this.initialIndex = 0,
  });

  final List<Widget> pages;
  final Widget Function(int selectedIndex, ValueChanged<int> onSelected)
  navigationBarBuilder;
  final Widget Function(
    int selectedIndex,
    ValueChanged<int> onSelected,
    bool extended,
  )?
  navigationRailBuilder;
  final bool showNavigation;
  final int initialIndex;

  @override
  State<PortalShell> createState() => _PortalShellState();
}

class _PortalShellState extends State<PortalShell> {
  late int _selectedIndex;

  @override
  void initState() {
    super.initState();
    _selectedIndex = _safeIndex(widget.initialIndex);
  }

  @override
  void didUpdateWidget(covariant PortalShell oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (widget.pages.isEmpty) return;
    if (oldWidget.initialIndex != widget.initialIndex) {
      _selectedIndex = _safeIndex(widget.initialIndex);
    } else if (_selectedIndex >= widget.pages.length) {
      _selectedIndex = widget.pages.length - 1;
    }
  }

  int _safeIndex(int requested) {
    if (widget.pages.isEmpty || requested < 0) return 0;
    if (requested >= widget.pages.length) return widget.pages.length - 1;
    return requested;
  }

  void _selectTab(int index) {
    if (index == _selectedIndex || index < 0 || index >= widget.pages.length) {
      return;
    }
    setState(() => _selectedIndex = index);
  }

  @override
  Widget build(BuildContext context) {
    assert(widget.pages.isNotEmpty, 'PortalShell requires at least one page.');

    final tabBody = IndexedStack(index: _selectedIndex, children: widget.pages);
    final width = MediaQuery.sizeOf(context).width;
    final useRail =
        widget.showNavigation &&
        widget.navigationRailBuilder != null &&
        width >= AppLayout.railBreakpoint;

    return PopScope(
      canPop: _selectedIndex == 0,
      onPopInvokedWithResult: (didPop, _) {
        if (!didPop && _selectedIndex != 0) setState(() => _selectedIndex = 0);
      },
      child: Scaffold(
        // Keep the stack at the same level when the window crosses the rail
        // breakpoint so text fields, scroll positions and focus survive.
        body: Row(
          children: [
            if (useRail)
              ColoredBox(
                color: AppColors.forest,
                child: SafeArea(
                  right: false,
                  child: widget.navigationRailBuilder!(
                    _selectedIndex,
                    _selectTab,
                    width >= 1100,
                  ),
                ),
              ),
            Expanded(child: tabBody),
          ],
        ),
        bottomNavigationBar: widget.showNavigation && !useRail
            ? widget.navigationBarBuilder(_selectedIndex, _selectTab)
            : null,
      ),
    );
  }
}
