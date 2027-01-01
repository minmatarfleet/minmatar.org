/* Copies what is in the field with this id, and says so in a toast (`copy_text`, helpers/toast.ts). */
function copyFitToClipboard(element_id, said, source) {
    var copyText = document.getElementById(element_id);

    copyText.select();
    copyText.setSelectionRange(0, 99999);

    window.copy_text(copyText.value, said);

    if (source && window.capture_event) window.capture_event('fitting_copied', { source: source });
}
