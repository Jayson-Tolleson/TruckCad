/**
 * GeoParametric3D Interactive Assembly Tree & Feature DAG Controller (Left Drawer).
 * Supports single click, Ctrl/Meta toggle, Shift-range click, ArrowUp/ArrowDown,
 * Shift+ArrowUp/Shift+ArrowDown, Ctrl/Meta+A (select all), and Space visibility toggle.
 */

export class AssemblyTreeUI {
  constructor(containerId = 'tree-content', options = {}) {
    this.container = typeof containerId === 'string' ? document.getElementById(containerId) : containerId;
    this.options = options;
    this.onSelectionChange = options.onSelectionChange || (() => {});
    this.onVisibilityToggle = options.onVisibilityToggle || (() => {});
    this.onDeleteNodes = options.onDeleteNodes || (() => {});

    this.treeData = {
      id: 'assy_root',
      name: 'Assembly_Main',
      type: 'ASSEMBLY',
      expanded: true,
      visible: true,
      children: [
        {
          id: 'part_001',
          name: '1-Foot Reference Block',
          type: 'PART',
          active: true,
          visible: true,
          children: []
        }
      ]
    };

    this.selectedIds = new Set(['part_001']);
    this.anchorId = 'part_001';
    this.lastSelectedId = 'part_001';

    this._initKeyboardEvents();
    this.render();
  }

  _getPartNodes() {
    return this.getAllFlatNodes().filter((n) => n.type === 'PART');
  }

  _notifySelection() {
    this.render();
    this.onSelectionChange(Array.from(this.selectedIds));
  }

  _initKeyboardEvents() {
    window.addEventListener('keydown', (e) => {
      if (e.target && ['INPUT', 'SELECT', 'TEXTAREA'].includes(e.target.tagName)) return;

      const partNodes = this._getPartNodes();
      if (e.code === 'Space') {
        if (this.selectedIds.size > 0) {
          e.preventDefault();
          this.selectedIds.forEach((id) => this.toggleNodeVisibility(id));
        }
        return;
      }

      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'a') {
        if (partNodes.length > 0) {
          e.preventDefault();
          this.selectedIds = new Set(partNodes.map((n) => n.id));
          this.anchorId = partNodes[0].id;
          this.lastSelectedId = partNodes[partNodes.length - 1].id;
          this._notifySelection();
        }
        return;
      }

      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
        if (partNodes.length === 0) return;
        e.preventDefault();
        const dir = e.key === 'ArrowDown' ? 1 : -1;
        let currIdx = partNodes.findIndex((n) => n.id === this.lastSelectedId);
        if (currIdx < 0) currIdx = dir > 0 ? -1 : partNodes.length;
        const nextIdx = Math.max(0, Math.min(partNodes.length - 1, currIdx + dir));
        const nextId = partNodes[nextIdx].id;

        if (e.shiftKey) {
          if (!this.anchorId || partNodes.findIndex((n) => n.id === this.anchorId) < 0) {
            this.anchorId = this.lastSelectedId || nextId;
          }
          const aIdx = partNodes.findIndex((n) => n.id === this.anchorId);
          const start = Math.min(aIdx, nextIdx);
          const end = Math.max(aIdx, nextIdx);
          this.selectedIds.clear();
          for (let i = start; i <= end; i++) {
            this.selectedIds.add(partNodes[i].id);
          }
          this.lastSelectedId = nextId;
        } else {
          this.selectedIds.clear();
          this.selectedIds.add(nextId);
          this.anchorId = nextId;
          this.lastSelectedId = nextId;
        }
        this._notifySelection();
      }
    });
  }

  getSelectedIds() {
    return Array.from(this.selectedIds);
  }

  setSelected(nodeId) {
    this.selectedIds.clear();
    if (Array.isArray(nodeId)) {
      nodeId.forEach((id) => { if (id) this.selectedIds.add(id); });
      this.anchorId = nodeId[0] || null;
      this.lastSelectedId = nodeId[nodeId.length - 1] || null;
    } else if (nodeId) {
      this.selectedIds.add(nodeId);
      this.anchorId = nodeId;
      this.lastSelectedId = nodeId;
    } else {
      this.anchorId = null;
      this.lastSelectedId = null;
    }
    this.render();
  }

  resetToDefault() {
    this.treeData = {
      id: 'assy_root',
      name: 'Assembly_Main',
      type: 'ASSEMBLY',
      expanded: true,
      visible: true,
      children: [
        {
          id: 'part_001',
          name: '1-Foot Reference Block',
          type: 'PART',
          active: true,
          visible: true,
          children: []
        }
      ]
    };
    this.selectedIds = new Set(['part_001']);
    this.anchorId = 'part_001';
    this.lastSelectedId = 'part_001';
    this._notifySelection();
  }

  syncDocument(docData) {
    if (!docData || !docData.parts) return;
    const partKeys = Object.keys(docData.parts);
    const validIds = new Set(partKeys);
    for (const id of Array.from(this.selectedIds)) {
      if (!validIds.has(id)) this.selectedIds.delete(id);
    }

    const children = partKeys.map((pk) => {
      const p = docData.parts[pk];
      const pid = p.part_id || pk;
      const features = (p.features || [])
        .filter((f) => !f.name.endsWith(' Feature') && f.type !== `PRIMITIVE_${(p.mesh_type || '').toUpperCase()}`)
        .map((f) => ({
          id: f.feature_id,
          name: f.name || f.type,
          type: 'FEATURE',
          active: false,
          visible: true,
          children: []
        }));
      return {
        id: pid,
        name: p.name || `Part ${pid}`,
        type: 'PART',
        active: this.selectedIds.has(pid),
        visible: p.visible !== false,
        children: features
      };
    });
    this.treeData.children = children;
    if (this.selectedIds.size === 0 && children.length > 0) {
      this.selectedIds = new Set([children[0].id]);
      this.anchorId = children[0].id;
      this.lastSelectedId = children[0].id;
    } else if (!validIds.has(this.lastSelectedId) && this.selectedIds.size > 0) {
      const first = Array.from(this.selectedIds)[0];
      this.lastSelectedId = first;
      this.anchorId = first;
    }
    this.render();
  }

  getAllFlatNodes(node = this.treeData, list = []) {
    list.push(node);
    if (node.children && node.children.length > 0) {
      node.children.forEach((child) => this.getAllFlatNodes(child, list));
    }
    return list;
  }

  findNodeById(id, node = this.treeData) {
    if (node.id === id) return node;
    if (node.children) {
      for (const child of node.children) {
        const found = this.findNodeById(id, child);
        if (found) return found;
      }
    }
    return null;
  }

  toggleNodeVisibility(nodeId) {
    const node = this.findNodeById(nodeId);
    if (!node) return;
    node.visible = !node.visible;
    if (node.type === 'ASSEMBLY' && node.children) {
      node.children.forEach((child) => {
        child.visible = node.visible;
        this.onVisibilityToggle(child.id, child.visible);
      });
    } else {
      this.onVisibilityToggle(nodeId, node.visible);
    }
    this.render();
  }

  handleNodeClick(nodeId, event) {
    const node = this.findNodeById(nodeId);
    const partNodes = this._getPartNodes();

    // Clicking the root Assembly selects all parts
    if (node && node.type === 'ASSEMBLY') {
      this.selectedIds = new Set(partNodes.map((n) => n.id));
      this.anchorId = partNodes.length ? partNodes[0].id : null;
      this.lastSelectedId = partNodes.length ? partNodes[partNodes.length - 1].id : null;
      this._notifySelection();
      return;
    }

    const isCtrl = event && (event.ctrlKey || event.metaKey);
    const isShift = event && event.shiftKey;

    if (isShift && (this.anchorId || this.lastSelectedId)) {
      const anchor = this.anchorId || this.lastSelectedId;
      const startIdx = partNodes.findIndex((n) => n.id === anchor);
      const currIdx = partNodes.findIndex((n) => n.id === nodeId);
      if (startIdx >= 0 && currIdx >= 0) {
        const lo = Math.min(startIdx, currIdx);
        const hi = Math.max(startIdx, currIdx);
        if (!isCtrl) this.selectedIds.clear();
        for (let i = lo; i <= hi; i++) {
          this.selectedIds.add(partNodes[i].id);
        }
        this.lastSelectedId = nodeId;
      }
    } else if (isCtrl) {
      if (this.selectedIds.has(nodeId)) {
        this.selectedIds.delete(nodeId);
      } else {
        this.selectedIds.add(nodeId);
      }
      this.anchorId = nodeId;
      this.lastSelectedId = nodeId;
    } else {
      this.selectedIds.clear();
      this.selectedIds.add(nodeId);
      this.anchorId = nodeId;
      this.lastSelectedId = nodeId;
    }

    this._notifySelection();
  }

  render() {
    if (!this.container) return;
    this.container.innerHTML = '';

    const rootEl = document.createElement('div');
    rootEl.className = 'tree-root';
    rootEl.tabIndex = 0;
    rootEl.style.outline = 'none';
    this._renderNode(this.treeData, rootEl, 0);
    this.container.appendChild(rootEl);

    if (window.lucide && typeof window.lucide.createIcons === 'function') {
      window.lucide.createIcons();
    }
  }

  _renderNode(node, parentEl, level) {
    const row = document.createElement('div');
    row.className = 'property-row tree-node-row';
    row.style.paddingLeft = `${level * 14 + 4}px`;
    row.style.cursor = 'pointer';
    row.style.borderRadius = '4px';
    row.style.transition = 'background 0.15s ease';
    row.style.userSelect = 'none';

    const partNodes = this._getPartNodes();
    const isAllSelected = node.type === 'ASSEMBLY' && partNodes.length > 0 && partNodes.every((n) => this.selectedIds.has(n.id));
    const isSelected = this.selectedIds.has(node.id) || isAllSelected;
    if (isSelected) {
      row.style.background = 'rgba(88, 166, 255, 0.22)';
      row.style.borderLeft = '3px solid var(--accent-color)';
    }

    const leftSection = document.createElement('div');
    leftSection.style.display = 'flex';
    leftSection.style.alignItems = 'center';
    leftSection.style.gap = '6px';

    const iconType = node.type === 'ASSEMBLY' ? 'folder' : 'box';
    const typeTag = node.type === 'ASSEMBLY' ? '[A]' : '[P]';

    leftSection.innerHTML = `
      <span style="font-size: 10px; color: var(--text-muted); font-weight: bold;">${typeTag}</span>
      <i data-lucide="${iconType}" style="width: 13px; height: 13px;"></i>
      <span style="font-size: 11px; font-weight: ${isSelected ? '600' : '400'}">${node.name}</span>
    `;

    const rightSection = document.createElement('div');
    rightSection.style.display = 'flex';
    rightSection.style.alignItems = 'center';
    rightSection.style.gap = '6px';

    const eyeBtn = document.createElement('span');
    eyeBtn.style.cursor = 'pointer';
    eyeBtn.style.color = node.visible ? 'var(--accent-color)' : 'var(--text-muted)';
    eyeBtn.title = node.visible ? 'Hide (Space)' : 'Show (Space)';
    eyeBtn.innerHTML = `<i data-lucide="${node.visible ? 'eye' : 'eye-off'}" style="width: 13px; height: 13px;"></i>`;

    eyeBtn.addEventListener('click', (e) => {
      e.stopPropagation();
      this.toggleNodeVisibility(node.id);
    });

    rightSection.appendChild(eyeBtn);
    row.appendChild(leftSection);
    row.appendChild(rightSection);

    row.addEventListener('click', (e) => {
      e.preventDefault();
      this.handleNodeClick(node.id, e);
    });
    parentEl.appendChild(row);

    if (node.children && node.children.length > 0) {
      node.children.forEach((child) => this._renderNode(child, parentEl, level + 1));
    }
  }
}
