# Green Spark: changes still to do, 7 December 2026

This covers the December request: the Regions page, the forms, the roles,
and matching the website with the console. Everything listed under "Done" is
on branch `claude/eloquent-rubin-rdembu`. Everything under "Left to do" is
not built yet.

## Done

1. **Regions on one page.** Divisions, districts, upazilas and regions sit in
   one tree, with search, totals and links to edit or delete each one. The
   separate Division, District and Upazila menu items are gone.
2. **Create region in one form.** You pick the division, district and upazila
   from the database. Each list narrows by the one above it. A new division,
   district or upazila can be added from the same form.
3. **Website control.** Messages now sit under Website control. Office work
   holds Clients, Survey, Product, Sales, Region and People.
4. **Pick from the database.** The client and survey forms take their upazila
   from a list grouped by district. Region, client and product are also
   chosen from lists, not typed.
5. **Step by step.** Long forms (client, survey, role) go one section at a
   time, with Back and Next. Short forms (region, staff, product) stay on one
   screen.
6. **Roles.** An administrator can create roles under People › Roles and tick
   what each one may view, create, edit or delete. Three roles come ready:
   - **Office admin**: full access, the same as the super admin.
   - **Field officer**: can view and create surveys and clients, but cannot
     change existing clients.
   - **Validator**: read-only access to clients, surveys, sales, products and
     regions. Validators see their own panel, with CSV exports and the signed
     forms and photographs. Every download is logged.
7. **Fixes.**
   - Opening a survey that has a signed form or photograph no longer crashes.
   - A record's page now lists its photographs and related records (for
     example, a client's surveys and sales).

## Left to do

### 1. Website text into the console, word for word

Some of the website's text is still written into the page templates, not
stored in the database, so it cannot be edited from the console yet. It
needs to move into the console as it is now, with no wording changes:

- **Programme pages (all six).** The literal text of each programme page.
  The fields for the attributes and steps exist, but the pages do not read
  them yet.
- **Site header and footer.** Main menu, mobile menu, top bar, contact
  details, the call-to-action band and the "meet us" window.
- **Other pages.** The remaining fixed text on Home, Projects, the project
  page, Events, the event page, Enquire, Feedback and Gallery.
- **Page titles and descriptions.** The browser title and search description
  of every page.

The pages must stay identical once moved; the golden-page check
(`manage.py snapshot_pages --check`) proves it. After that, the console's
Website control groups should be listed in the same order as the website.

### 2. Questions for Green Spark

- **Union and village.** These are still typed by hand, because the database
  has no list of unions or villages. Should we add those lists, so they are
  picked like upazilas?
- **Stock.** Stock is a single "in stock" number on each product. Should a
  sale lower it automatically? Should stock be tracked per region or per
  warehouse?
- **Survey questions.** The old panel's questionnaire asks more than the
  survey table stores today. The extra answers are kept together in one
  field ("answers with no column of their own"). To give each answer its
  own field, we need the full list of questions, or access to the old API.
- **Old files.** Signed forms and photographs from the old server are only
  recorded as addresses. Copying the files over is still to be done.
- **Field officers.** They cannot change clients that already exist. Should
  they be able to correct a client they created themselves, for example on
  the same day?

## Checks run before this push

- `manage.py test`: 720 tests, all passing.
- `manage.py snapshot_pages --check`: 22 of 22 pages match, on the
  development database and on a fresh one.
- `tools/check_static_refs.py`: every referenced static file exists.
- `manage.py makemigrations --check`: no missing migrations.

The offline previews (`html-preview/` and `office-preview/`, with their zip
files) are kept outside git.
