/* ==========================================================================
   SonicCheck — Modern Dark Product 主题模板（P0 骨架）
   由 widgets/theme/qss.py 用 string.Template 内存渲染后 setStyleSheet，
   不要把渲染结果写回 resources/。占位符取值见 widgets/theme/tokens.py。
   ========================================================================== */

* {
    outline: none;
}

QWidget {
    background-color: transparent;
    color: $text_primary;
    font-family: $font_family;
    font-size: $font_size_body;
}

QMainWindow, QDialog {
    background-color: $bg_base;
}

QLabel {
    background-color: transparent;
}

QLabel:disabled {
    color: $text_disabled;
}

QToolTip {
    background-color: $bg_card;
    color: $text_primary;
    border: 1px solid $line_border;
    border-radius: $radius_small;
    padding: $space_1 $space_2;
}

/* ---------------- 按钮 ---------------- */
QPushButton, QToolButton {
    background-color: $bg_raised;
    color: $text_primary;
    border: 1px solid $line_border;
    border-radius: $radius_control;
    padding: 6px $space_3;
    min-height: 18px;
}

QPushButton[class="toolbar"] {
    padding: 6px $space_2;
    font-size: $font_size_secondary;
}

QPushButton:hover, QToolButton:hover {
    background-color: $bg_hover;
    border-color: $line_border_strong;
}

QPushButton:pressed, QToolButton:pressed {
    background-color: $bg_active;
}

QPushButton:focus, QToolButton:focus {
    border-color: $accent_start;
}

QPushButton:disabled, QToolButton:disabled {
    background-color: $bg_inset;
    color: $text_disabled;
    border-color: $line_divider;
}

QPushButton:default {
    border-color: $accent_border;
}

QToolButton::menu-indicator, QPushButton::menu-indicator {
    image: none;
    width: 0px;
}

#StartButton {
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 $btn_primary_start, stop:1 $btn_primary_end);
    border: 1px solid $accent_border;
    color: $text_on_accent;
    font-weight: $font_weight_semibold;
    padding: 8px $space_4;
    border-radius: $radius_control;
}

#StartButton:hover {
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 $btn_primary_hover_start, stop:1 $btn_primary_hover_end);
    border-color: $accent_text;
}

#StartButton:pressed {
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 $btn_primary_pressed_start, stop:1 $btn_primary_pressed_end);
}

#StartButton:disabled {
    background-color: $bg_inset;
    color: $text_disabled;
    border-color: $line_divider;
}

/* ---------------- 顶栏 / 横幅 ---------------- */
#HeaderBar {
    background-color: $bg_sidebar;
    border-bottom: 1px solid $line_divider;
}

#AppTitle {
    font-size: $font_size_title;
    font-weight: $font_weight_semibold;
    color: $text_primary;
}

#VersionLabel {
    color: $text_muted;
    font-size: $font_size_secondary;
}

#PortableKeyBar, #VaultLockedBar {
    background-color: $warn_soft_bg;
    border-bottom: 1px solid $warn_soft_border;
}

#PortableKeyBar QLabel, #VaultLockedBar QLabel {
    color: $sem_warn;
    background-color: transparent;
}

/* ---------------- 左侧栏 ---------------- */
#LeftPanel {
    background-color: $bg_sidebar;
    border-right: 1px solid $line_divider;
}

QLabel[class="SectionTitle"] {
    color: $text_muted;
    font-size: $font_size_secondary;
    font-weight: $font_weight_semibold;
}

#DropArea {
    background-color: $bg_inset;
    border: 1px dashed $line_border_strong;
    border-radius: $radius_card;
    color: $text_secondary;
    padding: $space_3;
}

#DropArea:hover {
    border-color: $accent_start;
    color: $text_primary;
    background-color: $bg_card;
}

#DropArea:disabled {
    color: $text_disabled;
    border-color: $line_divider;
}

#FolderLabel, #CurrentFileLabel {
    color: $text_secondary;
    font-size: $font_size_secondary;
}

#Separator {
    background-color: $line_divider;
    border: none;
}

/* ---------------- 输入控件 ---------------- */
QLineEdit, QSpinBox, QComboBox, QPlainTextEdit, QTextEdit, QTextBrowser {
    background-color: $bg_inset;
    color: $text_primary;
    border: 1px solid $line_border;
    border-radius: $radius_control;
    padding: 5px $space_2;
    selection-background-color: $accent_soft;
    selection-color: $text_primary;
}

QLineEdit:focus, QSpinBox:focus, QComboBox:focus,
QPlainTextEdit:focus, QTextEdit:focus, QTextBrowser:focus {
    border-color: $accent_start;
}

QLineEdit:disabled, QSpinBox:disabled, QComboBox:disabled,
QPlainTextEdit:disabled, QTextEdit:disabled {
    background-color: $bg_base;
    color: $text_disabled;
    border-color: $line_divider;
}

QSpinBox::up-button, QSpinBox::down-button {
    background-color: $bg_raised;
    border: none;
    border-radius: 4px;
    width: 18px;
}

QSpinBox::up-button:hover, QSpinBox::down-button:hover {
    background-color: $bg_hover;
}

QComboBox::drop-down {
    border: none;
    width: 22px;
}

QComboBox QAbstractItemView {
    background-color: $bg_card;
    color: $text_primary;
    border: 1px solid $line_border;
    border-radius: $radius_control;
    selection-background-color: $bg_active;
    selection-color: $text_primary;
    outline: 0;
}

QCheckBox, QRadioButton {
    background-color: transparent;
    color: $text_primary;
    spacing: 6px;
}

QCheckBox:disabled, QRadioButton:disabled {
    color: $text_disabled;
}

/* ---------------- 表格 / 树 / 列表 ---------------- */
QTableView, QTableWidget, QTreeWidget, QListWidget {
    background-color: $bg_card;
    alternate-background-color: $bg_inset;
    color: $text_primary;
    border: 1px solid $line_border;
    border-radius: $radius_control;
    gridline-color: $line_divider;
    selection-background-color: $bg_selected;
    selection-color: $text_primary;
    outline: 0;
}

QTableView::item, QTableWidget::item, QTreeWidget::item, QListWidget::item {
    padding: 3px 6px;
    border: none;
}

QTableView::item:selected, QTableWidget::item:selected,
QTreeWidget::item:selected, QListWidget::item:selected {
    background-color: $bg_selected;
    color: $text_primary;
}

QHeaderView {
    background-color: $bg_card;
    border: none;
}

QHeaderView::section {
    background-color: $bg_sidebar;
    color: $text_secondary;
    border: none;
    border-bottom: 1px solid $line_border;
    padding: 6px $space_2;
    font-size: $font_size_secondary;
    font-weight: $font_weight_semibold;
}

QTableCornerButton::section {
    background-color: $bg_sidebar;
    border: none;
    border-bottom: 1px solid $line_border;
}

/* ---------------- 标签页 ---------------- */
QTabWidget::pane {
    background-color: $bg_card;
    border: 1px solid $line_border;
    border-radius: $radius_card;
    top: -1px;
}

QTabBar::tab {
    background-color: transparent;
    color: $text_secondary;
    border: 1px solid transparent;
    border-bottom: none;
    border-top-left-radius: $radius_control;
    border-top-right-radius: $radius_control;
    padding: 7px $space_4;
    margin-right: $space_1;
}

QTabBar::tab:hover {
    color: $text_primary;
    background-color: $bg_hover;
}

QTabBar::tab:selected {
    color: $text_primary;
    background-color: $bg_card;
    border-color: $line_border;
    font-weight: $font_weight_semibold;
}

/* ---------------- 分组框 ---------------- */
QGroupBox {
    background-color: $bg_card;
    border: 1px solid $line_border;
    border-radius: $radius_card;
    margin-top: $space_3;
    padding: $space_3;
    font-weight: $font_weight_semibold;
}

QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: $space_3;
    padding: 0 $space_1;
    color: $text_secondary;
    font-size: $font_size_secondary;
}

/* ---------------- 进度条 ---------------- */
QProgressBar {
    background-color: $bg_inset;
    border: 1px solid $line_border;
    border-radius: $radius_small;
    color: $text_secondary;
    text-align: center;
    font-size: $font_size_small;
}

QProgressBar::chunk {
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 $accent_start, stop:1 $accent_end);
    border-radius: 5px;
}

/* ---------------- 滚动条 / 分隔条 ---------------- */
QScrollBar:vertical {
    background: transparent;
    width: 10px;
    margin: 2px 2px 2px 0;
}

QScrollBar::handle:vertical {
    background-color: $scroll_handle;
    min-height: 28px;
    border-radius: 4px;
}

QScrollBar::handle:vertical:hover {
    background-color: $scroll_handle_hover;
}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0;
    background: none;
    border: none;
}

QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
    background: transparent;
}

QScrollBar:horizontal {
    background: transparent;
    height: 10px;
    margin: 0 2px 2px 2px;
}

QScrollBar::handle:horizontal {
    background-color: $scroll_handle;
    min-width: 28px;
    border-radius: 4px;
}

QScrollBar::handle:horizontal:hover {
    background-color: $scroll_handle_hover;
}

QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
    width: 0;
    background: none;
    border: none;
}

QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {
    background: transparent;
}

QSplitter::handle {
    background-color: $line_divider;
}

QSplitter::handle:horizontal {
    width: 1px;
}

QSplitter::handle:vertical {
    height: 1px;
}

/* ---------------- 菜单 / 状态栏 ---------------- */
QMenu {
    background-color: $bg_card;
    color: $text_primary;
    border: 1px solid $line_border;
    border-radius: $radius_control;
    padding: $space_1;
}

QMenu::item {
    padding: 6px 20px 6px $space_2;
    border-radius: $radius_small;
    background: transparent;
}

QMenu::item:selected {
    background-color: $bg_active;
}

QMenu::item:disabled {
    color: $text_disabled;
}

QMenu::separator {
    height: 1px;
    background: $line_divider;
    margin: $space_1 $space_2;
}

QStatusBar {
    background-color: $bg_sidebar;
    color: $text_secondary;
    border-top: 1px solid $line_divider;
}

QStatusBar::item {
    border: none;
}

QMessageBox QLabel {
    color: $text_primary;
}

QDialogButtonBox QPushButton {
    min-width: 72px;
}

/* ---------------- 主窗口卡片 / 日志 ---------------- */
#SummaryBar {
    background-color: transparent;
    border: none;
    border-radius: 0px;
}

#LogToggle, #LogClear {
    background: transparent;
    border: none;
    color: $text_muted;
    padding: 2px $space_2;
    border-radius: $radius_small;
}

#LogToggle:hover, #LogClear:hover {
    color: $text_primary;
    background-color: $bg_hover;
}

/* ================= P1：ui_kit 组件 / 结果显示升级 ================= */

[class="CardPanel"] {
    background-color: $bg_card;
    border: 1px solid $line_border;
    border-radius: $radius_card;
}

QFrame[class="Card"] {
    background-color: $bg_card;
    border: 1px solid $line_border;
    border-radius: $radius_card;
}

QFrame[class="Inset"] {
    background-color: $bg_inset;
    border: 1px solid $line_border;
    border-radius: $radius_control;
}

QFrame[class="EvidenceRow"] {
    background-color: $bg_inset;
    border: 1px solid $line_divider;
    border-radius: $radius_small;
}

QFrame[class="HintCard"] {
    background-color: $accent_soft;
    border: 1px solid $accent_border;
    border-radius: $radius_control;
}

QFrame[class="HintCard"][tone="warn"] {
    background-color: $warn_soft_bg;
    border-color: $warn_soft_border;
}

QFrame[class="HintCard"][tone="bad"] {
    background-color: $sem_bad_soft_bg;
    border-color: $sem_bad_soft_border;
}

/* 卡片标题 / 面板摘要 */
QLabel[class="CardTitle"] {
    color: $text_primary;
    font-size: $font_size_title;
    font-weight: $font_weight_semibold;
}

QLabel[class="CardSubtitle"] {
    color: $text_secondary;
    font-size: $font_size_secondary;
}

QLabel[class="PanelSummary"] {
    color: $text_primary;
    font-size: $font_size_secondary;
    font-weight: $font_weight_semibold;
}

QLabel[class="MutedNote"] {
    color: $text_muted;
    font-size: $font_size_secondary;
}

/* StatCard */
QFrame[class="StatCard"] {
    background-color: $bg_card;
    border: 1px solid $line_border;
    border-radius: $radius_card;
}

QFrame[class="StatCard"][accent="true"] {
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 $accent_soft, stop:0.7 $bg_card, stop:1 $bg_card);
    border-color: $accent_border;
}

QLabel[class="StatTitle"] {
    color: $text_secondary;
    font-size: $font_size_secondary;
}

QLabel[class="StatValue"] {
    color: $text_primary;
    font-size: 24px;
    font-weight: 600;
}

QFrame[class="StatCard"][accent="true"] QLabel[class="StatValue"] {
    color: $accent_text;
}

QLabel[class="StatSub"] {
    color: $text_muted;
    font-size: $font_size_small;
}

QLabel[class="StatIcon"] {
    background-color: transparent;
    border: none;
}

/* Badge */
QLabel[badge="true"] {
    background-color: $bg_raised;
    color: $text_secondary;
    border: 1px solid $line_border;
    border-radius: 9px;
    padding: 2px 8px;
    font-size: $font_size_small;
    font-weight: $font_weight_semibold;
}

QLabel[badge="true"][tone="ok"] {
    background-color: $sem_ok_soft_bg;
    border-color: $sem_ok_soft_border;
    color: $sem_ok;
}

QLabel[badge="true"][tone="warn"] {
    background-color: $sem_warn_soft_bg;
    border-color: $sem_warn_soft_border;
    color: $sem_warn;
}

QLabel[badge="true"][tone="bad"] {
    background-color: $sem_bad_soft_bg;
    border-color: $sem_bad_soft_border;
    color: $sem_bad;
}

QLabel[badge="true"][tone="info"] {
    background-color: $sem_info_soft_bg;
    border-color: $sem_info_soft_border;
    color: $sem_info;
}

QLabel[badge="true"][tone="neutral"] {
    background-color: $bg_raised;
    border-color: $line_border;
    color: $text_secondary;
}

QLabel[badge="true"][tone="accent"] {
    background-color: $accent_soft;
    border-color: $accent_border;
    color: $accent_text;
}

/* EmptyState */
QLabel[class="EmptyTitle"] {
    color: $text_primary;
    font-size: $font_size_title;
    font-weight: $font_weight_semibold;
}

QLabel[class="EmptyHint"] {
    color: $text_secondary;
    font-size: $font_size_secondary;
}

/* Toast */
QFrame[class="Toast"] {
    background-color: $bg_card;
    border: 1px solid $line_border_strong;
    border-radius: $radius_control;
}

QFrame[class="Toast"][tone="ok"] {
    border-color: $sem_ok_soft_border;
}

QFrame[class="Toast"][tone="warn"] {
    border-color: $sem_warn_soft_border;
}

QFrame[class="Toast"][tone="bad"] {
    border-color: $sem_bad_soft_border;
}

QFrame[class="Toast"][tone="info"] {
    border-color: $accent_border;
}

QLabel[class="ToastText"] {
    color: $text_primary;
    font-size: $font_size_secondary;
}

/* IconButton */
QToolButton[class="IconButton"] {
    background-color: transparent;
    border: 1px solid transparent;
    border-radius: $radius_control;
    padding: 0px;
}

QToolButton[class="IconButton"]:hover {
    background-color: $bg_hover;
    border-color: $line_border;
}

QToolButton[class="IconButton"]:pressed,
QToolButton[class="IconButton"]:checked {
    background-color: $bg_active;
    border-color: $accent_border;
}

/* SegmentedControl */
QFrame#SegmentedControl {
    background-color: $bg_inset;
    border: 1px solid $line_border;
    border-radius: $radius_control;
}

QPushButton[segment="true"] {
    background-color: transparent;
    border: none;
    border-radius: $radius_small;
    padding: 4px 10px;
    color: $text_secondary;
    font-size: $font_size_secondary;
}

QPushButton[segment="true"]:hover {
    color: $text_primary;
    background-color: $bg_hover;
}

QPushButton[segment="true"]:checked {
    color: $text_primary;
    background-color: $bg_active;
    font-weight: $font_weight_semibold;
}

/* 结果表：delegate 手绘行，QSS 只负责外框与表头 */
QTableView[class="resultTable"] {
    background-color: $bg_card;
    alternate-background-color: $bg_card;
    border: 1px solid $line_border;
    border-radius: $radius_card;
    gridline-color: $line_divider;
}

QTableView[class="resultTable"]::item {
    padding: 0px;
    border: none;
    background: transparent;
}

QTableView[class="resultTable"]::item:selected,
QTableView[class="resultTable"]::item:hover {
    background-color: transparent;
}

/* Inspector（只读） */
QFrame#InspectorPanel {
    background-color: $bg_card;
    border: 1px solid $line_border;
    border-radius: $radius_card;
}

QLabel#InspectorHeading {
    color: $text_muted;
    font-size: $font_size_small;
    font-weight: $font_weight_semibold;
}

QLabel#InspectorFilename {
    color: $text_primary;
    font-size: $font_size_title;
    font-weight: $font_weight_semibold;
}

QLabel#InspectorMeta {
    color: $text_secondary;
    font-size: $font_size_small;
}

QLabel#InspectorSummary {
    color: $text_secondary;
    font-size: $font_size_small;
}

QLabel#InspectorFoot {
    color: $text_muted;
    font-size: $font_size_small;
}

QLabel[class="InspectorSectionHead"] {
    color: $text_muted;
    font-size: $font_size_small;
    font-weight: $font_weight_semibold;
}

QLabel[class="InspectorMono"] {
    color: $accent_text;
    font-family: $font_mono;
    font-size: $font_size_small;
}

QLabel[class="InspectorAxis"] {
    color: $text_muted;
    font-family: $font_mono;
    font-size: 10px;
}

QWidget#EmptyState {
    background-color: transparent;
}

QScrollArea#InspectorScroll {
    background-color: transparent;
    border: none;
}

QScrollArea#InspectorScroll > QWidget > QWidget {
    background-color: transparent;
}

#LogView {
    background-color: $bg_inset;
    border: 1px solid $line_divider;
    border-radius: $radius_control;
    color: $text_secondary;
    font-family: $font_mono;
    font-size: $font_size_secondary;
    padding: $space_2;
}

/* ---------------- 工作台 / 对话框（P0 清除内联样式后归口）---------------- */
#WorkbenchSidePanel {
    background-color: $bg_card;
    border: 1px solid $line_border;
    border-radius: $radius_card;
}

#PageTitle {
    font-size: $font_size_title;
    font-weight: $font_weight_semibold;
    color: $text_primary;
}

#SubHeading {
    font-size: $font_size_body;
    font-weight: $font_weight_semibold;
    color: $text_primary;
}

#MutedHint {
    color: $text_secondary;
    font-size: $font_size_secondary;
}

/* v3.1.1 BL-026：健康卡便携模式状态说明 */
#PortableStatus {
    color: $text_muted;
    font-size: $font_size_secondary;
}

#WarnLabel, #RenameWarn {
    color: $sem_warn;
    font-size: $font_size_secondary;
}

#TagWriteSummary, #OrganizeSummary, #RenameSummary {
    font-weight: $font_weight_semibold;
    color: $text_primary;
}

#btn_adopt {
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 $btn_primary_start, stop:1 $btn_primary_end);
    border-color: $accent_border;
    color: $text_on_accent;
    font-weight: $font_weight_semibold;
}

#btn_ignore, #btn_undo {
    color: $sem_warn;
}

/* ---------------- 动态属性骨架（P1 状态组件用）---------------- */
QLabel[verdict="ok"] {
    color: $sem_ok;
}

QLabel[verdict="warn"] {
    color: $sem_warn;
}

QLabel[verdict="bad"] {
    color: $sem_bad;
}

QLabel[state="loading"] {
    color: $text_secondary;
}

QLabel[state="empty"] {
    color: $text_muted;
}

QLabel[state="error"] {
    color: $sem_bad;
}

QFrame[state="card"] {
    background-color: $bg_card;
    border: 1px solid $line_border;
    border-radius: $radius_card;
}
/* ================= P2a：壳层视觉收口（主窗口/左栏/工具栏/进度/日志） ================= */

/* --- 顶栏 --- */
QPushButton[class="headerPrimary"] {
    background-color: $accent_soft;
    border: 1px solid $accent_border;
    color: $accent_text;
    font-weight: $font_weight_semibold;
    padding: 6px $space_3;
    border-radius: $radius_control;
}

QPushButton[class="headerPrimary"]:hover {
    background-color: $bg_active;
    border-color: $accent_text;
    color: $text_primary;
}

QPushButton[class="headerBtn"] {
    background-color: transparent;
    border: 1px solid transparent;
    color: $text_secondary;
    padding: 6px $space_3;
    border-radius: $radius_control;
}

QPushButton[class="headerBtn"]:hover {
    background-color: $bg_hover;
    border-color: $line_border;
    color: $text_primary;
}

QPushButton[class="headerPrimary"]:disabled,
QPushButton[class="headerBtn"]:disabled {
    background-color: $bg_inset;
    border-color: $line_divider;
    color: $text_disabled;
}

#VersionLabel {
    background-color: $bg_raised;
    border: 1px solid $line_border;
    border-radius: 8px;
    color: $text_muted;
    font-size: $font_size_small;
    padding: 1px $space_2;
}

/* --- 左侧栏卡片 --- */
QFrame[class="SidebarCard"] {
    background-color: $bg_card;
    border: 1px solid $line_border;
    border-radius: $radius_card;
}

#LeftPanel QLabel[class="SectionTitle"] {
    color: $text_muted;
    font-size: $font_size_small;
    font-weight: $font_weight_semibold;
}

QLabel[class="FieldLabel"] {
    color: $text_secondary;
    font-size: $font_size_secondary;
}

#DropArea {
    background-color: $bg_inset;
    border: 1px dashed $line_border_strong;
    border-radius: $radius_control;
    color: $text_secondary;
    font-size: $font_size_secondary;
    padding: $space_2;
}

#DropArea:hover {
    border-color: $accent_start;
    color: $text_primary;
    background-color: $bg_hover;
}

#DropArea:disabled {
    color: $text_disabled;
    border-color: $line_divider;
}

#FolderLabel {
    color: $text_muted;
    font-size: $font_size_small;
}

#CurrentFileLabel {
    color: $text_secondary;
    font-size: $font_size_secondary;
}

#SelectFolderButton {
    background-color: $bg_raised;
    border-color: $line_border_strong;
}

#RecentButton {
    background-color: transparent;
    border: 1px solid $line_border;
    color: $text_secondary;
    padding: 6px $space_2;
    font-size: $font_size_secondary;
}

#RecentButton:hover {
    background-color: $bg_hover;
    border-color: $line_border_strong;
    color: $text_primary;
}

QPushButton[class="ghost"], QToolButton[class="ghost"] {
    background-color: transparent;
    border: 1px solid transparent;
    color: $text_secondary;
}

QPushButton[class="ghost"]:hover, QToolButton[class="ghost"]:hover {
    background-color: $bg_hover;
    border-color: $line_border;
    color: $text_primary;
}

QPushButton[class="ghost"]:pressed, QToolButton[class="ghost"]:pressed {
    background-color: $bg_active;
}

QPushButton[class="ghost"]:disabled, QToolButton[class="ghost"]:disabled {
    background-color: transparent;
    border-color: transparent;
    color: $text_disabled;
}

QCheckBox::indicator, QRadioButton::indicator {
    width: 14px;
    height: 14px;
    border: 1px solid $line_border_strong;
    background-color: $bg_inset;
}

QCheckBox::indicator {
    border-radius: 4px;
}

QRadioButton::indicator {
    border-radius: 7px;
}

QCheckBox::indicator:hover, QRadioButton::indicator:hover {
    border-color: $accent_start;
}

QCheckBox::indicator:checked {
    background-color: $accent_start;
    border-color: $accent_start;
    image: $check_icon_url;
}

QRadioButton::indicator:checked {
    background-color: $accent_start;
    border-color: $accent_start;
    image: $radio_icon_url;
}

QCheckBox::indicator:disabled, QRadioButton::indicator:disabled {
    border-color: $line_divider;
    background-color: $bg_base;
}

/* --- 结果表工具栏 --- */
QPushButton[class="toolbarPrimary"] {
    background-color: $accent_soft;
    border: 1px solid $accent_border;
    color: $accent_text;
    padding: 6px $space_3;
    font-size: $font_size_secondary;
    font-weight: $font_weight_semibold;
}

QPushButton[class="toolbarPrimary"]:hover {
    background-color: $bg_active;
    border-color: $accent_text;
    color: $text_primary;
}

QPushButton[class="toolbarPrimary"]:disabled {
    background-color: $bg_inset;
    border-color: $line_divider;
    color: $text_disabled;
}

QToolButton[class="toolbar"] {
    padding: 6px $space_2;
    font-size: $font_size_secondary;
}

#FilterCombo {
    min-width: 112px;
}

#SearchEdit {
    padding-left: 4px;
}

#MoreActionsButton {
    min-width: 56px;
}

/* --- 进度区（细条 + 外部百分比） --- */
#ProgressPercent {
    color: $text_secondary;
    font-family: $font_mono;
    font-size: $font_size_small;
}

QProgressBar#ProgressBar {
    background-color: $bg_inset;
    border: none;
    border-radius: 3px;
}

QProgressBar#ProgressBar::chunk {
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 $accent_start, stop:1 $accent_end);
    border-radius: 3px;
}

QProgressBar#ProgressBar[state="idle"]::chunk {
    background-color: transparent;
}

QProgressBar#ProgressBar[state="done"]::chunk {
    background-color: $sem_ok;
}

/* --- 日志抽屉 --- */
#LogPanel {
    background-color: $bg_base;
    border-top: 1px solid $line_divider;
}

/* --- P2b-1 顶栏命令入口与命令面板 --- */
QPushButton[class="commandTrigger"] {
    background-color: $bg_inset;
    color: $text_secondary;
    border: 1px solid $line_border;
    border-radius: $radius_control;
    padding: 5px $space_3;
    font-size: $font_size_secondary;
}
QPushButton[class="commandTrigger"]:hover {
    background-color: $bg_hover;
    border-color: $line_border_strong;
    color: $text_primary;
}
QPushButton[class="commandTrigger"]:focus {
    border-color: $accent_start;
}

QDialog#CommandPalette {
    background-color: transparent;
}

#PaletteCard {
    background-color: $bg_raised;
    border: 1px solid $line_border_strong;
    border-radius: $radius_card;
}

#PaletteSearch {
    background-color: $bg_inset;
    border: 1px solid $accent_border;
    border-radius: $radius_control;
    padding: 7px $space_3;
    font-size: $font_size_body;
}
#PaletteSearch:focus {
    border-color: $accent_start;
}

#PaletteList {
    background-color: transparent;
    border: none;
    border-radius: 0;
    padding: 0;
    outline: 0;
}
#PaletteList::item,
#PaletteList::item:selected {
    background-color: transparent;
    color: $text_primary;
    border: none;
    padding: 0;
}

#PaletteStatus {
    color: $text_secondary;
    font-size: $font_size_small;
}
#PaletteStatus[state="warn"] {
    color: $sem_warn;
}
#PaletteHint {
    color: $text_muted;
    font-size: $font_size_small;
}

/* --- P2b-2 单壳：左导航 / 工作台嵌入页 / 顶栏曲库切换器 --- */
#NavRail {
    background-color: $bg_sidebar;
    border-right: 1px solid $line_divider;
}
#NavRail QLabel[class="NavSection"] {
    color: $text_muted;
    font-size: $font_size_small;
    font-weight: $font_weight_semibold;
    padding: $space_1 2px;
}
#NavRail QLabel[class="NavFootnote"] {
    color: $text_muted;
    font-size: $font_size_small;
    padding: 2px;
}
QPushButton[class="navItem"] {
    background-color: transparent;
    color: $text_secondary;
    border: 1px solid transparent;
    border-radius: $radius_control;
    padding: 7px $space_2;
    text-align: left;
    font-size: $font_size_secondary;
}
QPushButton[class="navItem"]:hover {
    background-color: $bg_hover;
    border-color: transparent;
    color: $text_primary;
}
QPushButton[class="navItem"]:checked {
    background-color: $accent_soft;
    border-color: $accent_border;
    color: $text_primary;
}
QPushButton[class="navItem"]:checked:hover {
    background-color: $accent_soft;
    border-color: $accent_border;
}
QPushButton[class="navItem"]:focus {
    border-color: $accent_start;
}

QToolButton[class="librarySwitcher"] {
    background-color: $bg_inset;
    color: $text_secondary;
    border: 1px solid $line_border;
    border-radius: $radius_control;
    padding: 5px $space_3;
    font-size: $font_size_secondary;
    text-align: left;
}
QToolButton[class="librarySwitcher"]:hover {
    background-color: $bg_hover;
    border-color: $line_border_strong;
    color: $text_primary;
}
QToolButton[class="librarySwitcher"]:focus {
    border-color: $accent_start;
}

#WorkbenchPage {
    background-color: $bg_base;
}
#WorkbenchWindow {
    background-color: $bg_base;
}

/* --- P2c-1 Inspector：只读详情 / 对比 / 结果 --- */
QLabel#InspectorResultTitle {
    color: $text_primary;
    font-size: $font_size_title;
    font-weight: $font_weight_semibold;
}
QLabel#InspectorResultText {
    color: $text_secondary;
    font-size: $font_size_secondary;
}
QPlainTextEdit#InspectorResultDetail {
    background-color: $bg_inset;
    border: 1px solid $line_border;
    border-radius: $radius_control;
    color: $text_secondary;
    font-family: $font_mono;
    font-size: $font_size_small;
    padding: $space_2;
}
QTableWidget#InspectorCompareTable {
    background-color: $bg_inset;
    alternate-background-color: $bg_raised;
    border: 1px solid $line_border;
    border-radius: $radius_control;
    color: $text_secondary;
    font-size: $font_size_small;
    gridline-color: $line_divider;
    outline: 0;
}
QTableWidget#InspectorCompareTable::item {
    padding: 3px $space_1;
}
QComboBox#InspectorCompareGroup {
    background-color: $bg_inset;
    border: 1px solid $line_border;
    border-radius: $radius_control;
    color: $text_primary;
    padding: 4px $space_2;
    font-size: $font_size_secondary;
}
QComboBox#InspectorCompareGroup:focus {
    border-color: $accent_start;
}
QLabel[class="InspectorMeta"] {
    color: $text_muted;
    font-size: $font_size_small;
}
QLabel[class="InspectorDetailValue"] {
    color: $text_secondary;
    font-size: $font_size_small;
}
QPushButton[class="inspectorLink"] {
    background-color: transparent;
    border: none;
    color: $text_muted;
    font-size: $font_size_small;
    padding: 2px 0;
    text-align: left;
}
QPushButton[class="inspectorLink"]:hover {
    color: $accent_text;
}
QPushButton[class="inspectorLink"]:disabled {
    color: $text_disabled;
}
QLabel#ScanSummary {
    color: $text_secondary;
    font-size: $font_size_small;
}
QPushButton#ScanSettingsButton {
    padding: 6px $space_2;
    text-align: left;
}

/* ---------------- P3 三态 / Toast 动作 / 设置卡片 / 快捷键帮助 ---------------- */
QPushButton[class="emptyAction"] {
    background-color: $bg_raised;
    border: 1px solid $accent_border;
    border-radius: $radius_control;
    color: $accent_text;
    font-size: $font_size_secondary;
    padding: 7px 16px;
}
QPushButton[class="emptyAction"]:hover {
    background-color: $bg_hover;
    border-color: $accent_start;
}
QPushButton[class="emptyAction"]:focus {
    border-color: $accent_start;
}
QPushButton[class="toastAction"] {
    background-color: transparent;
    border: none;
    color: $accent_text;
    font-size: $font_size_secondary;
    font-weight: $font_weight_semibold;
    padding: 2px 4px;
}
QPushButton[class="toastAction"]:hover {
    color: $text_primary;
}
QPushButton[class="toastAction"]:focus {
    border: 1px solid $accent_start;
    border-radius: $radius_small;
}
QScrollArea#SettingsScroll {
    background-color: transparent;
    border: none;
}
QWidget#SettingsContent {
    background-color: transparent;
}
QGroupBox[class="SettingsCard"] {
    background-color: $bg_card;
    border: 1px solid $line_border;
    border-radius: $radius_card;
    margin-top: $space_3;
    padding: $space_4 $space_3 $space_3 $space_3;
}
QGroupBox[class="SettingsCard"]::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: $space_3;
    padding: 0 $space_1;
    color: $text_primary;
    font-size: $font_size_secondary;
    font-weight: $font_weight_semibold;
}
QDialog#ShortcutsDialog {
    background-color: $bg_base;
}
QTableWidget#ShortcutsTable {
    background-color: $bg_card;
    alternate-background-color: $bg_raised;
    border: 1px solid $line_border;
    border-radius: $radius_card;
    color: $text_primary;
    font-size: $font_size_secondary;
    gridline-color: $line_divider;
    outline: 0;
}
QTableWidget#ShortcutsTable::item {
    padding: 6px $space_2;
    border-bottom: 1px solid $line_divider;
}
QTableWidget#ShortcutsTable QHeaderView::section {
    background-color: $bg_sidebar;
    border: none;
    border-bottom: 1px solid $line_border;
    color: $text_secondary;
    font-size: $font_size_small;
    font-weight: $font_weight_semibold;
    padding: 6px $space_2;
}
