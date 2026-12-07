# Green Spark: changes still to do, 7 December 2026

This covers the December request: the Regions page, the forms, the roles,
and matching the website with the console. Everything listed under "Done" is
on branch `claude/eloquent-rubin-rdembu`. The items under "Left to do" cannot
be built until Green Spark sends what each one needs.

## Done

1. **Regions on one page.** Divisions, districts, upazilas, unions and
   regions sit in one tree, with search, totals and links to edit or delete
   each one. The separate Division, District and Upazila menu items are gone.
2. **Create region in one form.** You pick the division, district and upazila
   from the database. Each list narrows by the one above it. A new division,
   district or upazila can be added from the same form.
3. **Website control.** Messages now sit under Website control. Office work
   holds Clients, Survey, Product, Sales, Region and People. The Website
   control groups are listed in the same order as the website.
4. **Pick from the database.** The client and survey forms take their upazila
   from a list grouped by district. Region, client and product are also
   chosen from lists, not typed.
5. **Unions.** Each upazila has a list of unions, added from the Regions page
   ("New union"). In the client and survey forms, once an upazila is chosen,
   only its unions are offered. Unions already typed on old records are kept
   as they are. Villages are still typed by hand.
6. **Stock follows sales.** Recording a sale takes its quantity off the
   product's stock. Rejecting or deleting the sale puts it back, and editing
   the quantity or product adjusts it. A sale for more than is in stock is
   refused with a message. Sales imported from the old panel do not change
   stock.
7. **Step by step.** Long forms (client, survey, role, page text) go one
   section at a time, with Back and Next. Short forms (region, staff,
   product) stay on one screen.
8. **Roles.** An administrator can create roles under People › Roles and tick
   what each one may view, create, edit or delete. Three roles come ready:
   - **Office admin**: full access, the same as the super admin.
   - **Field officer**: can view and create surveys and clients, but cannot
     change existing clients.
   - **Validator**: read-only access to clients, surveys, sales, products,
     regions and unions. Validators see their own panel, with CSV exports and
     the signed forms and photographs. Every download is logged.
9. **Website text in the console, word for word.** Website control › Page
   text lists every page in the website's order. Opening one shows each
   heading, paragraph, button and picture description on it, in the bands of
   the page, with the original wording shown under anything changed. This
   covers the six programme pages, the header, menus, top bar, footer, the
   call-to-action band, the "meet us" window, and the fixed text on every
   other page. The phone, email, addresses and map links come from
   Settings › Contact details. The pages are identical to before the move.
10. **Fixes.**
    - Opening a survey that has a signed form or photograph no longer
      crashes.
    - A record's page now lists its photographs and related records (for
      example, a client's surveys and sales).
    - The unused programme "attribute" and "step" tables were removed; their
      words are now in Page text.

## Left to do

These need something from Green Spark before they can be built:

- **Survey questions.** The old panel's questionnaire asks more than the
  survey table stores today. The extra answers are kept together in one
  field ("answers with no column of their own"). To give each answer its
  own field, we need the full list of questions, or access to the old API.
- **Old files.** Signed forms and photographs from the old server are only
  recorded as addresses. Copying them over needs access to the old server
  or an export of the files.

## Kept as they are, by decision

- **Field officers** can create clients and surveys but not change existing
  clients, as asked.
- **Stock** is one number per product, not per region or warehouse.
- **Wording that is part of the page's workings** stays in the templates:
  the 404 and 500 pages, form field labels, pagination and breadcrumbs.
- **Programme stage, lead programme and "show on website"** are kept on each
  programme record in the console. They do not change the programme pages,
  which are laid out by hand.

## Checks run before this commit

- `manage.py test`: 747 tests, all passing.
- `manage.py snapshot_pages --check`: 22 of 22 pages match, on the
  development database and on a fresh one.
- `tools/check_static_refs.py`: every referenced static file exists.
- `manage.py makemigrations --check`: no missing migrations.

The offline previews (`html-preview/` and `office-preview/`, with their zip
files) are kept outside git.
