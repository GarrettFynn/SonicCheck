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
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 $accent_start, stop:1 $accent_end);
    border: 1px solid $accent_border;
    color: $text_on_accent;
    font-weight: $font_weight_semibold;
    padding: 8px $space_4;
    border-radius: $radius_control;
}

#StartButton:hover {
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 $accent_hover_start, stop:1 $accent_hover_end);
    border-color: $accent_text;
}

#StartButton:pressed {
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 $accent_pressed_start, stop:1 $accent_pressed_end);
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
    background-color: $bg_card;
    border: 1px solid $line_border;
    border-radius: $radius_card;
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

#WarnLabel, #RenameWarn {
    color: $sem_warn;
    font-size: $font_size_secondary;
}

#TagWriteSummary, #OrganizeSummary, #RenameSummary {
    font-weight: $font_weight_semibold;
    color: $text_primary;
}

#btn_adopt {
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 $accent_start, stop:1 $accent_end);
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