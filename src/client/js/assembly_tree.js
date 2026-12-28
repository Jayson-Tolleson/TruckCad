/**
 * GeoParametric3D Interactive Assembly Tree & Feature DAG Controller (Left Drawer).
 * Supports click-to-expand/collapse dropdowns, B-Rep / composite STL sub-part breakout,
 * individually selectable parts & sub-components, Ctrl/Meta toggle, Shift-range click,
 * ArrowUp/ArrowDown, Ctrl/Meta+A (select all), and Space visibility toggle.
 */

export class AssemblyTreeUI {
  constructor(containerId = 'tree-content', options = {}) {
    this.container = typeof containerId === 'string' ? document.getElementById(containerId) : containerId;
    this.options = options;
    this.onSelectionChange = options.onSelectionChange || (() => {});
    this.onVisibilityToggle = options.onVisibilityToggle || (() => {});
    this.onDeleteNodes = options.onDeleteNodes || (() => {});
    this.onBreakoutPart = options.onBreakoutPart || null;
    this.onDraftObjectSelectionChange = options.onDraftObjectSelectionChange || (() => {});
    this.onCrossSectionSelect = options.onCrossSectionSelect || (() => {});
    this.selectedCrossSectionId = null;

    // Persist dropdown open/closed state across syncDocument calls
    this.expandedState = new Map([['assy_root', true]]);
    this.breakoutBusyIds = new Set();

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
    this.selectedDraftObjectIds = new Set();
    this.anchorId = 'part_001';
    this.lastSelectedId = 'part_001';

    this._initKeyboardEvents();
    this.render();
  }

  _isSelectableType(type) {
    return type === 'PART' || type === 'SUBPART';
  }

  _getSelectableNodes(visibleOnly = false) {
    const out = [];
    const walk = (node) => {
      if (this._isSelectableType(node.type)) out.push(node);
      if (node.children && node.children.length > 0) {
        if (!visibleOnly || this.isExpanded(node.id)) {
          node.children.forEach(walk);
        }
      }
    };
    walk(this.treeData);
    return out;
  }

  _getPartNodes() {
    return this._getSelectableNodes(false);
  }

  isExpanded(nodeId) {
    if (this.expandedState.has(nodeId)) return this.expandedState.get(nodeId);
    const node = this.findNodeById(nodeId);
    if (!node) return false;
    return node.type === 'ASSEMBLY' ? true : !!node.expanded;
  }

  setExpanded(nodeId, expanded) {
    this.expandedState.set(nodeId, !!expanded);
    const node = this.findNodeById(nodeId);
    if (node) node.expanded = !!expanded;
    this.render();
  }

  toggleExpanded(nodeId) {
    this.setExpanded(nodeId, !this.isExpanded(nodeId));
  }

  setBreakoutBusy(nodeId, busy) {
    if (busy) this.breakoutBusyIds.add(nodeId);
    else this.breakoutBusyIds.delete(nodeId);
    this.render();
  }

  _notifySelection() {
    this.render();
    this.onSelectionChange(Array.from(this.selectedIds));
  }

  _initKeyboardEvents() {
    window.addEventListener('keydown', (e) => {
      if (e.target && ['INPUT', 'SELECT', 'TEXTAREA'].includes(e.target.tagName)) return;

      const partNodes = this._getSelectableNodes(true);
      if (e.code === 'Space') {
        if (this.selectedIds.size > 0) {
          e.preventDefault();
          this.selectedIds.forEach((id) => this.toggleNodeVisibility(id));
        }
        return;
      }

      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'a') {
        const allSelectable = this._getSelectableNodes(false);
        if (allSelectable.length > 0) {
          e.preventDefault();
          this.selectedIds = new Set(allSelectable.map((n) => n.id));
          this.anchorId = allSelectable[0].id;
          this.lastSelectedId = allSelectable[allSelectable.length - 1].id;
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

  getSelectedDraftObjectIds() {
    return Array.from(this.selectedDraftObjectIds);
  }

  getSelectedDraftObjects() {
    const selected = this.selectedDraftObjectIds;
    return this.getAllFlatNodes().filter((node) => node.type === 'DRAFT_OBJECT' && selected.has(node.id));
  }

  setSelectedIds(ids) {
    this.setSelected(ids);
  }

  setSelected(nodeId) {
    this.selectedIds.clear();
    if (this.selectedDraftObjectIds.size) {
      this.selectedDraftObjectIds.clear();
      this.onDraftObjectSelectionChange([], null);
    }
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
    this.expandedState = new Map([['assy_root', true]]);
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

  _buildFeatureNodes(p) {
    const raw = (p.features || [])
      .filter((f) => !String(f.name || '').endsWith(' Feature') && f.type !== `PRIMITIVE_${(p.mesh_type || '').toUpperCase()}`);
    const byId = new Map();
    const nodes = raw.map((f) => {
      const parameters = f.parameters || {};
      const provisional = !!parameters.provisional;
      const isDraft = String(f.type || '').startsWith('DRAFT_');
      const node = {
        id: f.feature_id,
        name: provisional ? `${f.name || f.type} · Pending` : (f.name || f.type),
        type: provisional ? 'DRAFT_PREVIEW' : (isDraft ? 'DRAFT_OBJECT' : (f.type === 'SECTION_SLICE' || f.type === 'SECTION_CURVE' ? f.type : 'FEATURE')),
        featureType: f.type,
        parameters,
        provisional,
        parentPartId: p.part_id || null,
        active: false,
        visible: true,
        expanded: this.expandedState.get(f.feature_id) ?? false,
        children: []
      };
      byId.set(node.id, node);
      return node;
    });
    const roots = [];
    for (const node of nodes) {
      const parentId = node.parameters?.parent_feature_id;
      if (parentId && byId.has(parentId)) {
        byId.get(parentId).children.push(node);
      } else {
        roots.push(node);
      }
    }
    return roots;
  }

  syncDocument(docData) {
    if (!docData || !docData.parts) return;
    const partKeys = Object.keys(docData.parts);
    const validIds = new Set(partKeys);
    const validDraftIds = new Set();
    for (const id of Array.from(this.selectedIds)) {
      if (!validIds.has(id)) this.selectedIds.delete(id);
    }
    for (const pid of partKeys) {
      for (const feature of (docData.parts[pid]?.features || [])) {
        if (String(feature.type || '').startsWith('DRAFT_')) validDraftIds.add(feature.feature_id);
      }
    }
    for (const id of Array.from(this.selectedDraftObjectIds)) {
      if (!validDraftIds.has(id)) this.selectedDraftObjectIds.delete(id);
    }

    // Build flat map of all nodes first
    const nodeMap = new Map();
    const byName = new Map();
    partKeys.forEach((pk) => {
      const p = docData.parts[pk];
      const pid = p.part_id || pk;
      const params = p.params || {};
      const isSketchSession = !!params.sketch_provisional;
      if (isSketchSession && !this.expandedState.has(pid)) this.expandedState.set(pid, true);
      const node = {
        id: pid,
        name: isSketchSession ? `${p.name || `Sketch ${pid}`} · In Progress` : (p.name || `Part ${pid}`),
        type: isSketchSession ? 'SKETCH_SESSION' : 'PART',
        provisional: isSketchSession,
        meshType: p.mesh_type || '',
        sourceFormat: String(params.source_format || '').toLowerCase(),
        breakoutKind: params.breakout_kind || '',
        parentPartId: params.parent_part_id || null,
        active: this.selectedIds.has(pid),
        visible: p.visible !== false,
        expanded: this.expandedState.has(pid) ? this.expandedState.get(pid) : false,
        features: this._buildFeatureNodes(p),
        subparts: [],
        children: []
      };
      nodeMap.set(pid, node);
      if (node.name) byName.set(node.name, node);
    });

    // Attach B-Rep / STL breakout sub-parts under their parent node
    const topLevel = [];
    for (const node of nodeMap.values()) {
      let parentNode = node.parentPartId && nodeMap.get(node.parentPartId);
      if (!parentNode) {
        // Fallback naming heuristic for previously split STEP/STL components
        const m = /^(.*)_(?:part\d+|Solid_\d+)$/i.exec(node.name);
        if (m && byName.has(m[1]) && byName.get(m[1]).id !== node.id) {
          parentNode = byName.get(m[1]);
        }
      }
      if (parentNode && parentNode.id !== node.id) {
        node.type = 'SUBPART';
        parentNode.subparts.push(node);
      } else {
        topLevel.push(node);
      }
    }

    // Finalize children (breakout sub-parts first, then CAD feature nodes)
    for (const node of nodeMap.values()) {
      node.children = [...node.subparts, ...node.features];
      if (node.subparts.length > 0 && !this.expandedState.has(node.id)) {
        this.expandedState.set(node.id, true);
        node.expanded = true;
      }
    }

    const joints = Array.isArray(docData.joints) ? docData.joints : [];
    if (joints.length > 0) {
      topLevel.push({
        id: 'joints_root',
        name: `Joints (${joints.length})`,
        type: 'JOINTS_FOLDER',
        visible: true,
        expanded: this.expandedState.has('joints_root') ? this.expandedState.get('joints_root') : true,
        children: joints.map((j) => ({
          id: j.id,
          name: `${String(j.joint_type || 'rigid').toUpperCase()} · ${j.part_a_name || j.part_a} ↔ ${j.part_b_name || j.part_b}`,
          type: 'JOINT',
          visible: true,
          expanded: false,
          children: [],
          jointData: j
        }))
      });
    }
    this.treeData.children = topLevel;
    this.treeData.expanded = this.expandedState.has('assy_root') ? this.expandedState.get('assy_root') : true;

    const allSelectable = this._getSelectableNodes(false);
    if (this.selectedIds.size === 0 && allSelectable.length > 0) {
      this.selectedIds = new Set([allSelectable[0].id]);
      this.anchorId = allSelectable[0].id;
      this.lastSelectedId = allSelectable[0].id;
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
    if ((node.type === 'ASSEMBLY' || (node.type === 'PART' && node.subparts && node.subparts.length > 0)) && node.children) {
      const cascade = (n, vis) => {
        n.visible = vis;
        if (this._isSelectableType(n.type)) {
          this.onVisibilityToggle(n.id, vis);
        }
        if (n.children) n.children.forEach((c) => cascade(c, vis));
      };
      if (node.type === 'PART') {
        // Parent envelope stays hidden/toggled independently when cascading sub-parts
        this.onVisibilityToggle(node.id, node.visible);
      }
      node.children.forEach((child) => cascade(child, node.visible));
    } else {
      this.onVisibilityToggle(nodeId, node.visible);
    }
    this.render();
  }

  handleNodeClick(nodeId, event) {
    const node = this.findNodeById(nodeId);
    if (!node) return;
    const partNodes = this._getSelectableNodes(true);

    // Clicking the root Assembly selects all parts & sub-parts
    if (node.type === 'ASSEMBLY') {
      const allSel = this._getSelectableNodes(false);
      this.selectedIds = new Set(allSel.map((n) => n.id));
      this.anchorId = allSel.length ? allSel[0].id : null;
      this.lastSelectedId = allSel.length ? allSel[allSel.length - 1].id : null;
      this._notifySelection();
      return;
    }

    // A live sketch session is a temporary DAG container. Clicking its row
    // only expands/collapses it; it never changes the active model selection.
    if (node.type === 'SKETCH_SESSION') {
      this.toggleExpanded(node.id);
      return;
    }

    // Provisional children are visible in the DAG immediately, but are not
    // eligible for downstream feature commands until Commit hardens them.
    if (node.type === 'DRAFT_PREVIEW') return;

    if (node.featureType === 'FEAT_XSECTION' || node.type === 'SECTION_SLICE' || node.type === 'SECTION_CURVE') {
      this.selectedCrossSectionId = node.id;
      if (node.children && node.children.length > 0 && !this.isExpanded(node.id)) {
        this.expandedState.set(node.id, true);
      }
      this.onCrossSectionSelect(node);
      this.render();
      return;
    }

    // Draft entities are independently selectable DAG children. They do not
    // enter the part-selection set used by viewport body operations.
    if (node.type === 'DRAFT_OBJECT') {
      const isCtrlDraft = event && (event.ctrlKey || event.metaKey);
      if (!isCtrlDraft) this.selectedDraftObjectIds.clear();
      if (isCtrlDraft && this.selectedDraftObjectIds.has(node.id)) {
        this.selectedDraftObjectIds.delete(node.id);
      } else {
        this.selectedDraftObjectIds.add(node.id);
      }
      this.render();
      this.onDraftObjectSelectionChange(this.getSelectedDraftObjects(), node);
      return;
    }

    // Clicking a feature/part ends the previous draft-only selection so a
    // later Pocket does not accidentally re-use an unrelated old profile.
    if (node.type === 'FEATURE') {
      return;
    }
    if (this.selectedDraftObjectIds.size) {
      this.selectedDraftObjectIds.clear();
      this.onDraftObjectSelectionChange([], null);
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
    row.style.paddingRight = '4px';
    row.style.cursor = 'pointer';
    row.style.borderRadius = '4px';
    row.style.transition = 'background 0.15s ease';
    row.style.userSelect = 'none';
    row.style.display = 'flex';
    row.style.alignItems = 'center';
    row.style.justifyContent = 'space-between';
    row.style.gap = '4px';

    const hasChildren = !!(node.children && node.children.length > 0);
    const expanded = hasChildren ? this.isExpanded(node.id) : false;

    const allSel = this._getSelectableNodes(false);
    const isAllSelected = node.type === 'ASSEMBLY' && allSel.length > 0 && allSel.every((n) => this.selectedIds.has(n.id));
    const isSelected = this.selectedIds.has(node.id) || this.selectedDraftObjectIds.has(node.id) || isAllSelected;
    if (isSelected) {
      row.style.background = 'rgba(88, 166, 255, 0.22)';
      row.style.borderLeft = '3px solid var(--accent-color)';
    }

    const leftSection = document.createElement('div');
    leftSection.style.display = 'flex';
    leftSection.style.alignItems = 'center';
    leftSection.style.gap = '4px';
    leftSection.style.minWidth = '0';
    leftSection.style.flex = '1';

    // Dropdown caret for click-to-expand/collapse
    const caret = document.createElement('span');
    caret.style.display = 'inline-flex';
    caret.style.alignItems = 'center';
    caret.style.justifyContent = 'center';
    caret.style.width = '14px';
    caret.style.height = '14px';
    caret.style.flexShrink = '0';
    caret.style.fontSize = '10px';
    caret.style.color = hasChildren ? 'var(--text-primary)' : 'transparent';
    caret.textContent = hasChildren ? (expanded ? '▾' : '▸') : '·';
    if (hasChildren) {
      caret.title = expanded ? 'Collapse' : 'Expand';
      caret.addEventListener('click', (e) => {
        e.stopPropagation();
        this.toggleExpanded(node.id);
      });
    }
    leftSection.appendChild(caret);

    let iconType = 'box';
    let typeTag = '[P]';
    if (node.type === 'ASSEMBLY') { iconType = 'folder'; typeTag = '[A]'; }
    else if (node.type === 'SKETCH_SESSION') { iconType = 'pen-tool'; typeTag = '[SK*]'; }
    else if (node.type === 'DRAFT_PREVIEW') { iconType = 'circle-dashed'; typeTag = '[D*]'; }
    else if (node.meshType === 'sketch') { iconType = 'pen-tool'; typeTag = '[SK]'; }
    else if (node.type === 'SUBPART') { iconType = 'component'; typeTag = node.breakoutKind === 'brep_solid' ? '[B]' : '[S]'; }
    else if (node.type === 'DRAFT_OBJECT') { iconType = 'minus'; typeTag = '[D]'; }
    else if (node.type === 'JOINTS_FOLDER') { iconType = 'link-2'; typeTag = '[J]'; }
    else if (node.type === 'JOINT') { iconType = 'link'; typeTag = '[J]'; }
    else if (node.featureType === 'FEAT_XSECTION') { iconType = 'scissors'; typeTag = '[XS]'; }
    else if (node.type === 'SECTION_SLICE') { iconType = 'layers'; typeTag = '[SL]'; }
    else if (node.type === 'SECTION_CURVE') { iconType = 'minus'; typeTag = '[L]'; }
    else if (node.type === 'FEATURE') { iconType = 'git-branch'; typeTag = '[F]'; }

    const tagEl = document.createElement('span');
    tagEl.style.fontSize = '9px';
    tagEl.style.color = node.type === 'SUBPART' ? '#7dd3fc' : 'var(--text-muted)';
    tagEl.style.fontWeight = 'bold';
    tagEl.style.flexShrink = '0';
    tagEl.textContent = typeTag;
    leftSection.appendChild(tagEl);

    const iconEl = document.createElement('i');
    iconEl.setAttribute('data-lucide', iconType);
    iconEl.style.width = '12px';
    iconEl.style.height = '12px';
    iconEl.style.flexShrink = '0';
    leftSection.appendChild(iconEl);

    const nameEl = document.createElement('span');
    nameEl.style.fontSize = '11px';
    nameEl.style.fontWeight = isSelected ? '600' : '400';
    nameEl.style.whiteSpace = 'nowrap';
    nameEl.style.overflow = 'hidden';
    nameEl.style.textOverflow = 'ellipsis';
    nameEl.style.opacity = node.visible === false ? '0.5' : '1';
    if (node.provisional || node.type === 'DRAFT_PREVIEW' || node.type === 'SKETCH_SESSION') {
      nameEl.style.color = '#fbbf24';
    }
    nameEl.title = node.name;
    nameEl.textContent = node.name;
    leftSection.appendChild(nameEl);

    if (node.subparts && node.subparts.length > 0) {
      const badge = document.createElement('span');
      badge.style.fontSize = '9px';
      badge.style.padding = '0 5px';
      badge.style.borderRadius = '8px';
      badge.style.background = 'rgba(56, 189, 248, 0.16)';
      badge.style.color = '#7dd3fc';
      badge.style.flexShrink = '0';
      badge.textContent = `${node.subparts.length}`;
      badge.title = `${node.subparts.length} B-Rep / mesh sub-parts`;
      leftSection.appendChild(badge);
    }

    const rightSection = document.createElement('div');
    rightSection.style.display = 'flex';
    rightSection.style.alignItems = 'center';
    rightSection.style.gap = '4px';
    rightSection.style.flexShrink = '0';

    // Inline B-Rep / composite STL breakout trigger button
    if (node.type === 'PART' && typeof this.onBreakoutPart === 'function' && (!node.subparts || node.subparts.length === 0)) {
      const splitBtn = document.createElement('span');
      const isBusy = this.breakoutBusyIds.has(node.id);
      splitBtn.style.cursor = isBusy ? 'wait' : 'pointer';
      splitBtn.style.color = isBusy ? '#fde68a' : 'var(--text-muted)';
      splitBtn.style.display = 'inline-flex';
      splitBtn.style.alignItems = 'center';
      splitBtn.title = isBusy ? 'Breaking out components…' : 'Break out B-Rep solids / unfused STL parts';
      splitBtn.innerHTML = `<i data-lucide="${isBusy ? 'loader' : 'split'}" style="width: 12px; height: 12px;"></i>`;
      splitBtn.addEventListener('click', (e) => {
        e.stopPropagation();
        if (!isBusy) this.onBreakoutPart(node.id, node.name);
      });
      rightSection.appendChild(splitBtn);
    }

    if (node.type !== 'FEATURE' && node.type !== 'DRAFT_OBJECT' && node.type !== 'DRAFT_PREVIEW' && node.type !== 'SKETCH_SESSION' && node.type !== 'JOINT' && node.type !== 'JOINTS_FOLDER') {
      const eyeBtn = document.createElement('span');
      eyeBtn.style.cursor = 'pointer';
      eyeBtn.style.display = 'inline-flex';
      eyeBtn.style.alignItems = 'center';
      eyeBtn.style.color = node.visible ? 'var(--accent-color)' : 'var(--text-muted)';
      eyeBtn.title = node.visible ? 'Hide (Space)' : 'Show (Space)';
      eyeBtn.innerHTML = `<i data-lucide="${node.visible ? 'eye' : 'eye-off'}" style="width: 12px; height: 12px;"></i>`;

      eyeBtn.addEventListener('click', (e) => {
        e.stopPropagation();
        this.toggleNodeVisibility(node.id);
      });
      rightSection.appendChild(eyeBtn);
    }

    row.appendChild(leftSection);
    row.appendChild(rightSection);

    row.addEventListener('click', (e) => {
      e.preventDefault();
      this.handleNodeClick(node.id, e);
    });
    parentEl.appendChild(row);

    if (hasChildren && expanded) {
      node.children.forEach((child) => this._renderNode(child, parentEl, level + 1));
    }
  }
}
