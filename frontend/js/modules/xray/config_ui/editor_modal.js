import { showToast } from "../../../ui.js";
import { t } from "../../../i18n.js";
import { ui } from "../../../../facade/index.js";

export function initEditorModal() {
    window.openJsonEditModal = function(title, currentObj, onSave) {
        const modal = ui.el("jsonModal.root");
        if (!modal) return;

        ui.setText("jsonModal.title", title);
        ui.setText("jsonModal.label", t("config_json_modal_label", "Введите корректный JSON-код:"));
        ui.setValue("jsonModal.textarea", JSON.stringify(currentObj, null, 2));

        ui.openModal("jsonModal.root");

        const saveBtn = ui.el("jsonModal.saveBtn");
        const newSaveBtn = saveBtn.cloneNode(true);
        saveBtn.parentNode.replaceChild(newSaveBtn, saveBtn);

        const cancelBtn = ui.el("jsonModal.cancelBtn");
        const newCancelBtn = cancelBtn.cloneNode(true);
        cancelBtn.parentNode.replaceChild(newCancelBtn, cancelBtn);

        const closeBtn = ui.el("jsonModal.closeBtn");
        const newCloseBtn = closeBtn.cloneNode(true);
        closeBtn.parentNode.replaceChild(newCloseBtn, closeBtn);

        const closeModal = () => ui.closeModal("jsonModal.root");

        newCancelBtn.addEventListener("click", closeModal);
        newCloseBtn.addEventListener("click", closeModal);

        newSaveBtn.addEventListener("click", async () => {
            const textVal = ui.getValue("jsonModal.textarea") ?? "";
            let parsed = null;
            try {
                parsed = JSON.parse(textVal);
            } catch (err) {
                showToast(t("config_invalid_json", "Некорректный формат JSON"), "error");
                return;
            }

            newSaveBtn.disabled = true;
            try {
                await onSave(parsed);
                closeModal();
            } catch (err) {
                showToast(err.message || t("config_save_error", "Ошибка при сохранении"), "error");
            } finally {
                newSaveBtn.disabled = false;
            }
        });
    };
}
