export const actionTable =
    "w-full text-left [overflow-wrap:anywhere] [&_th]:px-2 [&_td]:px-2 [&_thead_th]:py-2 [&_tbody_td]:py-2";
export const choiceTable = `${actionTable} [&_tbody_td]:align-top`;
export const choiceRadioRow =
    "relative has-checked:bg-accent/10 has-[:enabled:not(:checked)]:hover:bg-accent/5 has-focus-visible:outline-2 has-focus-visible:-outline-offset-2 has-focus-visible:outline-accent";
export const choiceRadioCell =
    "align-top py-2 [&_label]:py-0 [&_label]:after:absolute [&_label]:after:inset-0 [&_input]:relative [&_input]:z-1";
