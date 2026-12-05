"use strict";
{
    const $ = django.jQuery;
    const profileFields = new Set(["weapon_profile", "weapon_profiles_field"]);

    function equipmentId(element) {
        const row = element.closest("tr");
        const equipment = row && row.querySelector('[name$="-equipment"]');
        if (equipment && equipment.value) {
            return equipment.value;
        }
        return element.dataset.equipmentId || "";
    }

    function patch(element) {
        if (!profileFields.has(element.dataset.fieldName)) {
            return;
        }
        const select2 = $(element).data("select2");
        if (!select2 || element.dataset.profileFilter === "1") {
            return;
        }
        // Select2 copies ajax.data onto dataAdapter.ajaxOptions at init.
        // Replacing the original options leaves the live requests unchanged.
        const ajaxOptions =
            select2.dataAdapter && select2.dataAdapter.ajaxOptions;
        if (!ajaxOptions || typeof ajaxOptions.data !== "function") {
            return;
        }
        element.dataset.profileFilter = "1";
        const original = ajaxOptions.data;
        ajaxOptions.data = function (params) {
            const data = original.call(this, params);
            data.equipment = equipmentId(element);
            return data;
        };
    }

    function patchAll(root) {
        (root || document)
            .querySelectorAll(".admin-autocomplete")
            .forEach(patch);
    }

    // Django initialises select2 from autocomplete.js. This file can be
    // parsed first; a zero-delay timer runs after that ready queue.
    function patchAfterSelect2(root) {
        setTimeout(() => patchAll(root), 0);
    }

    $(function () {
        patchAfterSelect2(document);
    });

    document.addEventListener("formset:added", (event) => {
        patchAfterSelect2(event.target);
    });
}
