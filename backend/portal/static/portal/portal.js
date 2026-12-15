(() => {
  const sidebar = document.querySelector('[data-mobile-sidebar]');
  const overlay = document.querySelector('[data-mobile-menu-overlay]');
  const openButton = document.querySelector('[data-mobile-menu-toggle]');
  const workspace = document.querySelector('.portal-workspace');
  if (!sidebar || !overlay || !openButton || !workspace) return;

  const desktop = window.matchMedia('(min-width: 1024px)');
  const masthead = openButton.closest('header');
  const setOpen = (open, restoreFocus = false) => {
    const drawer = open && !desktop.matches;
    sidebar.classList.toggle('-translate-x-full', !drawer);
    sidebar.inert = !desktop.matches && !drawer;
    workspace.inert = drawer;
    masthead.inert = drawer;
    overlay.classList.toggle('hidden', !drawer);
    openButton.setAttribute('aria-expanded', String(drawer));
    document.body.classList.toggle('overflow-hidden', drawer);
    if (drawer) (sidebar.querySelector('[aria-current="page"]') || sidebar.querySelector('a'))?.focus();
    else if (restoreFocus && !desktop.matches) openButton.focus();
  };

  openButton.addEventListener('click', () => setOpen(true));
  overlay.addEventListener('click', () => setOpen(false, true));
  document.addEventListener('keydown', (event) => {
    if (openButton.getAttribute('aria-expanded') !== 'true') return;
    if (event.key === 'Escape') setOpen(false, true);
    if (event.key !== 'Tab') return;
    const items = [...sidebar.querySelectorAll('a[href], button:enabled')];
    const first = items[0];
    const last = items.at(-1);
    if (event.shiftKey && document.activeElement === first) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault();
      first.focus();
    }
  });
  // Only crossing the breakpoint closes the menu. Changes to browser chrome
  // and the on-screen keyboard can also generate resize events on phones.
  desktop.addEventListener('change', () => setOpen(false, sidebar.contains(document.activeElement)));
  setOpen(false);
})();

(() => {
  document.querySelectorAll('[data-password-toggle]').forEach((button) => {
    const input = button.closest('.password-control')?.querySelector('input');
    if (!input) return;

    button.addEventListener('click', () => {
      const revealing = input.type === 'password';
      input.type = revealing ? 'text' : 'password';
      button.textContent = revealing ? 'Hide' : 'Show';
      button.setAttribute('aria-label', revealing ? 'Hide password' : 'Show password');
      input.focus();
    });
  });
})();

(() => {
  document.querySelectorAll('form[data-submit-once]').forEach((form) => {
    form.addEventListener('submit', (event) => {
      const button = event.submitter || form.querySelector('button[type="submit"]');
      if (!button) return;
      if (button.disabled) {
        event.preventDefault();
        return;
      }
      button.disabled = true;
      button.setAttribute('aria-busy', 'true');
      button.textContent = button.dataset.loadingLabel || 'Please wait…';
    });
  });
})();

(() => {
  const affiliation = document.getElementById('id_is_school_affiliated');
  const schoolName = document.querySelector('[data-school-name-field]');
  if (!affiliation || !schoolName) return;

  // Shows and enables the school name only for school-affiliated clubs.
  const updateSchoolField = () => {
    schoolName.hidden = !affiliation.checked;
    const input = schoolName.querySelector('input');
    if (input) input.disabled = !affiliation.checked;
  };

  affiliation.addEventListener('change', updateSchoolField);
  updateSchoolField();
})();

(() => {
  const root = document.querySelector('[data-account-tabs]');
  if (!root) return;

  const tabs = [...root.querySelectorAll('[data-account-tab]')];
  const panels = [...root.querySelectorAll('[data-account-panel]')];
  const validTypes = new Set(tabs.map((tab) => tab.dataset.accountTab));

  // Selects an account-creation tab and optionally preserves it in the URL hash.
  const activate = (type, updateHash = false) => {
    if (!validTypes.has(type)) return;
    tabs.forEach((tab) => {
      const selected = tab.dataset.accountTab === type;
      tab.setAttribute('aria-selected', String(selected));
      tab.tabIndex = selected ? 0 : -1;
    });
    panels.forEach((panel) => {
      panel.hidden = panel.dataset.accountPanel !== type;
    });
    if (updateHash) history.replaceState(null, '', `#${type}`);
  };

  tabs.forEach((tab, index) => {
    tab.addEventListener('click', () => activate(tab.dataset.accountTab, true));
    tab.addEventListener('keydown', (event) => {
      if (!['ArrowLeft', 'ArrowRight'].includes(event.key)) return;
      event.preventDefault();
      const direction = event.key === 'ArrowRight' ? 1 : -1;
      const next = tabs[(index + direction + tabs.length) % tabs.length];
      activate(next.dataset.accountTab, true);
      next.focus();
    });
  });

  const hashType = window.location.hash.slice(1);
  activate(validTypes.has(hashType) ? hashType : root.dataset.defaultAccountTab);
})();

(() => {
  document.querySelectorAll('[data-copy-target]').forEach((button) => {
    button.addEventListener('click', async () => {
      const target = document.getElementById(button.dataset.copyTarget);
      if (!target) return;
      const originalLabel = button.dataset.copyLabel || button.textContent;
      try {
        await navigator.clipboard.writeText(target.textContent.trim());
        button.textContent = 'Copied';
        button.setAttribute('aria-live', 'polite');
      } catch (_) {
        const range = document.createRange();
        range.selectNodeContents(target);
        const selection = window.getSelection();
        selection.removeAllRanges();
        selection.addRange(range);
        button.textContent = 'Select and copy';
      }
      window.setTimeout(() => {
        button.textContent = originalLabel;
      }, 2500);
    });
  });
})();

(() => {
  const tables = new Map();

  document.querySelectorAll('.portal-table').forEach((table) => {
    const headings = [...table.querySelectorAll('thead th')].map((th) => th.textContent.trim());
    table.querySelectorAll('[data-filter-row]').forEach((row) => {
      [...row.cells].forEach((cell, index) => {
        if (!index || !headings[index]) return;
        const label = document.createElement('span');
        label.className = 'roster-field';
        label.setAttribute('aria-hidden', 'true');
        label.textContent = headings[index];
        cell.prepend(label);
      });
    });
    table.classList.add('roster-ready');
  });

  // Keeps independent search and filter selections for each portal table.
  const getTableState = (targetId) => {
    if (!tables.has(targetId)) {
      tables.set(targetId, { query: '', filters: new Map() });
    }
    return tables.get(targetId);
  };

  // Combines table search and column filters, then updates the empty state.
  const applyFilters = (targetId) => {
    const table = document.getElementById(targetId);
    if (!table) return;

    const state = getTableState(targetId);
    const rows = table.querySelectorAll('[data-filter-row]');
    let visible = 0;

    rows.forEach((row) => {
      const searchText = (row.dataset.search || row.textContent).toLowerCase();
      const matchesSearch = searchText.includes(state.query);
      const matchesFilters = [...state.filters.entries()].every(
        ([key, value]) => !value || row.dataset[key] === value,
      );
      const show = matchesSearch && matchesFilters;
      row.hidden = !show;
      if (show) visible += 1;
    });

    const emptyState = document.querySelector(`[data-filter-empty="${targetId}"]`);
    if (emptyState) emptyState.hidden = visible !== 0;
    const count = document.querySelector(`[data-filter-count="${targetId}"]`);
    if (count) count.textContent = visible === rows.length ? '' : `Showing ${visible} of ${rows.length}`;
  };

  document.querySelectorAll('[data-table-search]').forEach((input) => {
    const targetId = input.dataset.tableSearch;
    input.addEventListener('input', () => {
      getTableState(targetId).query = input.value.trim().toLowerCase();
      applyFilters(targetId);
    });
  });

  document.querySelectorAll('[data-table-filter]').forEach((select) => {
    const targetId = select.dataset.tableFilter;
    const key = select.dataset.filterKey;
    select.addEventListener('change', () => {
      getTableState(targetId).filters.set(key, select.value);
      applyFilters(targetId);
    });
  });
})();

(() => {
  const dialog = document.querySelector('[data-confirm-dialog]');
  if (!dialog) return;

  const title = dialog.querySelector('[data-confirm-title]');
  const message = dialog.querySelector('[data-confirm-message]');
  const confirmButton = dialog.querySelector('[data-confirm-button]');
  let pendingForm = null;

  document.querySelectorAll('form[data-confirm]').forEach((form) => {
    form.addEventListener('submit', (event) => {
      event.preventDefault();
      pendingForm = form;
      title.textContent = form.dataset.confirmTitle || 'Confirm action';
      message.textContent = form.dataset.confirmMessage || 'This action cannot be undone.';
      confirmButton.textContent = form.dataset.confirmAction || 'Confirm';

      if (typeof dialog.showModal === 'function') {
        dialog.showModal();
      } else if (window.confirm(message.textContent)) {
        form.submit();
      }
    });
  });

  dialog.addEventListener('close', () => {
    if (dialog.returnValue === 'confirm' && pendingForm) {
      const form = pendingForm;
      pendingForm = null;
      form.submit();
      return;
    }
    pendingForm = null;
  });
})();
