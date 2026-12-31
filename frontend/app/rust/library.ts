// The Rust component library: the shared components every page builds from.
// Each entry needs a stories file under rust/stories/<category path>/ (the
// category lower-cased, spaces as hyphens: 'Components/Data display' ->
// components/data-display/) whose `component` is that file and whose title
// starts with the category (testing/rust/library.test.ts enforces it).
// Feature-specific blocks (fleet boards, campaign tables, ...) stay out.
//
// Tiers (rust/docs/Architecture.mdx): Foundations (tokens, type, icons; pages
// generated from src/styles, not listed here) -> Layout (composition
// primitives) -> Components (by purpose) -> EVE (domain components, SDE) ->
// Page (page chrome).
export const RUST_LIBRARY = {
    'Layout': [
        'compositions/Wrapper', 'compositions/Grid', 'compositions/FlexInline', 'compositions/FlexInlineSiblings',
        'compositions/Flexblock', 'compositions/FixedFluid', 'compositions/FluidFixed', 'compositions/BlockList',
        'compositions/XFadeScroll',
    ],
    'Components/Forms': [
        'blocks/Button', 'blocks/StylessButton', 'blocks/ButtonStack', 'blocks/ButtonConfirm', 'blocks/ClipboardButton',
        'blocks/Input', 'blocks/SearchField', 'blocks/InputError', 'blocks/Select', 'blocks/Textarea',
        'blocks/RadioCheckInput', 'blocks/Switch', 'blocks/SaveBar',
        'blocks/FlatPicker', 'blocks/Kbd', 'blocks/Combobox',
    ],
    'Components/Feedback': [
        'blocks/EmptyState', 'blocks/ErrorRefetch', 'blocks/ShowAlert', 'blocks/Toast', 'blocks/Progress',
        'blocks/Countdown', 'blocks/LocalTime', 'blocks/CountUpAnimation', 'blocks/LazyPartial',
        'blocks/SkipToContent',
    ],
    'Components/Data display': [
        'blocks/Badge', 'blocks/Tag', 'blocks/NotificationBadge',
        'blocks/ContentFeature', 'blocks/ContentNewsGrid',
        'blocks/DebugTag', 'blocks/ComponentBlock', 'blocks/ComponentBlockHeader', 'blocks/CollapsibleBlock',
        'blocks/CollapsableButton', 'blocks/StatCard', 'blocks/RowList', 'blocks/DataGrid', 'blocks/DataGridSkeleton', 'blocks/DataTable', 'blocks/Chart', 'blocks/Carousel', 'blocks/TextGroup', 'blocks/DescriptionList',
        'blocks/Square', 'blocks/Markdown', 'blocks/SettingRow', 'blocks/SettingsGroup', 'blocks/NumberNameTooltip',
        'blocks/Tile', 'blocks/OptionCard', 'blocks/PictureCard',
    ],
    'Components/Navigation': [
        'blocks/ActionMenu', 'blocks/ActionMenuItem', 'blocks/Dropdown', 'blocks/SectionTabs', 'blocks/SectionTabPanel',
        'blocks/SettingsLayout',
        'blocks/HtmxPager', 'blocks/FilterChip', 'blocks/ChipGroup', 'blocks/FilterLine', 'blocks/FilterMenu', 'blocks/ExternalLink',
    ],
    'Components/Overlays': [
        'blocks/Dialog', 'blocks/DialogActions', 'blocks/DialogBase', 'blocks/DialogButton', 'blocks/AlertDialog', 'blocks/ConfirmDialog', 'blocks/DestructiveConfirm', 'blocks/Modal',
        'blocks/ContentViewer', 'blocks/ContentViewerLink', 'blocks/FittingView', 'blocks/FittingViewLink', 'blocks/Tippy',
    ],
    'EVE': [
        'blocks/Picture', 'blocks/CharacterPicture', 'blocks/CorporationPicture', 'blocks/ItemPicture',
        'blocks/CorporationBadge', 'blocks/AllianceBadge', 'blocks/PilotBadge', 'blocks/ItemBadge',
        'blocks/CharacterCard', 'blocks/TimezoneTags',
        // SDE: static data shown and searched (src/helpers/sde/, rust/fixtures/sde.json)
        'blocks/sde/SecurityStatus', 'blocks/sde/MetaGroupTag', 'blocks/sde/ShipSlots', 'blocks/sde/SolarSystemTag',
        'blocks/sde/TypeRow', 'blocks/sde/TypeResults', 'blocks/sde/SolarSystemResults', 'blocks/sde/TypeSearch',
        'blocks/sde/SolarSystemSearch',
    ],
    'Page': [
        'page/PageLayout', 'page/PageTitle', 'page/PageShare', 'page/PageHeading', 'page/PageBar', 'page/PageFormButton', 'page/PageHelp', 'page/PageFoot', 'blocks/Hero',
        'page/PageBreadcrumbs',
        'layout/TextBox', 'layout/Context',
    ],
} as const

export type RustCategory = keyof typeof RUST_LIBRARY

// Icons and logos are Foundations: gallery stories render every file in
// src/components/icons/ and src/components/logos/ (rust/components/*Gallery.astro).
