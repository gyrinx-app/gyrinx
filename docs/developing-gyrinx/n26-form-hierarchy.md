# N26 form hierarchy

Use the [campaign settings preview](/n26/design/view/form-page/) to review the
default type scale in a complete form. The [form-page gallery](/n26/design/c/form-page/)
shows the same example alongside its source. The example has editable controls and
a disabled save button. It also includes a rich text editor, an image picker,
repeatable side jobs, and checkbox cards with dependent weapon options.

| Role | Size | Weight | Use |
| --- | --- | --- | --- |
| Page title | 24px on small screens, 30px from `sm` | Semibold | Name the task in the page's `h1`. |
| Section heading | 18px | Semibold | Name each major topic in an `h2`. |
| Page lead and section copy | 16px | Regular | Explain the task or topic at body size. |
| Control values and radio choices | 14px | Regular | Match the label size and use a lighter weight. |
| Fieldset legend | 16px | Semibold | Name a set of controls that share a purpose. |
| Field label | 14px | Medium | Name the individual control. |
| Field help | 14px | Regular | Explain a constraint, default or consequence of that control. |

Use `c-n26.form-section` or React `FormSection` to divide a long form into
topics. Give each section an introduction when it helps someone make a decision.
Use spacing to show the section boundaries.

Use [`c-n26.form-fieldset`](/n26/design/c/form-fieldset/) in Cotton or native
`fieldset` and `legend` elements in React for a shared question or a set of
controls such as a date range. Retain individual control labels and associate
shared instructions with the fieldset using `aria-describedby`. Pass a unique
`id` with `description` to the Cotton component to create that association.
Use the field label size and weight when a legend names a single question,
such as “Who can join”. In Cotton, set `single_field` on the fieldset. Use the
larger legend for a group of fields with their own labels, such as a date range.

Place short field help below the control. Put instructions above a control when
someone needs them before entering a value. Associate either placement with the
control via `aria-describedby`. Use the React `Field` adapter for this association
in workflows. In Cotton, give the label and control a matching `for` and `id`
and give referenced help its own unique `id`.

Related short fields can sit side by side on wider screens. Stack them on narrow
screens and keep their labels and help close to their controls. Keep the
instructions at their own level in the hierarchy when a label or a legend wraps.

Cotton labels and React field labels share the same recipe. Default inputs,
textareas and native selects use the control size in the table. Explicit size
variants remain available for controls with a different layout role.

Use a question-mark help button for optional context, such as an example or
background someone may want to read. Keep constraints and instructions needed
to complete the form visible. In Cotton, pass `help_text` and a specific
`help_label` to a form section or fieldset. For field-level help, place
`c-n26.help-popover` beside the label, outside the label element. React workflows
can place the existing `HelpPopover` beside the relevant heading or label.

When users can add several copies of a group, give each copy a padded border
and put its legend in the border to show which controls belong to that copy.

## Compare form surfaces

The preview switches between the hierarchy reference and two app forms,
**Edit campaign** and **Create a gang**. Each form can sit on the page
background, in one card, or in separate section cards.

The preview defaults to section cards for rollout review. The cards give
each major topic a visible boundary while the page heading and save action sit
outside them. Compare the page background and one-card layouts at phone width,
where card padding reduces the space for fields and choices.
