# Server update prompt: bring in the whole old database

For a site that is already live. `DEPLOY-PROMPT.md` is the first deployment;
this is the update after it. Paste everything below the line into an AI
assistant session that has a shell on the server, or follow it yourself,
step by step. Part A runs on a computer, not the server. Part B runs on the
server as `root`.

---

## What this update does

The site at greensparksolutions.com is live. Its console was loaded from the
old panel's API, which has no sales, no stock, no staff and no files. That is
why it shows 0 sales, products at 0 stock and no photographs or signed forms.
This update brings in everything from the old system's full backup:

- 200 sales;
- the stock: Double Burner Stove 200 and Single Burner Stove 30;
- a new **Raw materials** section under Product, holding the nine stove parts
  and the 5 deliveries they came in;
- the 13 staff accounts, each in the role matching its old one;
- the photographs and signed forms on clients and surveys, about 15.5 GB.

It also brings these console changes:
- a **PDF Form** button on the client and survey lists;
- step 2 of the forms no longer jumps to the map;
- the maps show a coloured dot;
- team leaders can have a photo;
- the Our team hero picture can be changed.

## Rules that are not optional

1. **Never put a token or password on the command line.** Type it only at the
   prompts.
2. **Never commit or copy anywhere else:**
   - the backup;
   - any `*.sqlite3` file;
   - `/srv/gssl/private` or `/etc/gssl/gssl.env`.

   They hold names, phone numbers, national IDs, home locations and signed
   forms.
3. **Never write the backup repository's name or the token into this
   repository.** This repository is public.
4. **Nobody changes the super admin's password except the super admin.**

## Before you start: two things from the backup's owner

The old system's backup is in a private GitHub repository. Only its owner can
make a key for it. Ask them to send you, privately (not in a public channel,
an issue or a commit):

1. **The backup repository's name,** as `OWNER/NAME`.
2. **A token that can only read it.** The owner makes it on GitHub: Settings
   → Developer settings → Personal access tokens → Fine-grained tokens →
   Generate new token.
   - **Repository access:** *Only select repositories*, then the backup
     repository. Add the code repository too only if Part A below is
     skipped.
   - **Permissions:** Contents: *Read-only*. Nothing else.
   - **Expiration:** 1 day.

   The owner deletes it on GitHub as soon as the import is done (step 6).

## Part A: put the new code where the server pulls from (on a computer)

The server pulls from `Rabbi-2529/greenspark`. The new code is on `main` of
`Deep-RB/Green-Spark-Solutions-LTD-Main-site`, ahead of it. Someone with push
access to Rabbi's repository runs this:

    git clone https://github.com/Rabbi-2529/greenspark.git
    cd greenspark
    git pull --ff-only https://github.com/Deep-RB/Green-Spark-Solutions-LTD-Main-site.git main
    git push origin main

- The Deep-RB repository is private, so git asks you to sign in. Use a GitHub
  account that can read it. For the password, use a token, not the account
  password.
- This must then print `the new code is in`:

      git merge-base --is-ancestor f4c670c HEAD && echo "the new code is in"

- If `--ff-only` refuses, Rabbi's repository has a commit that the Deep-RB
  one does not. Stop and send the message it printed. Do not force-push.

**If nobody can push to Rabbi's repository today,** skip Part A. In Part B,
step 2, pull straight from the Deep-RB repository instead. That is shown there.

## Part B: on the server, as root

### 1. Take a backup first

    sudo -u gssl /srv/gssl/app/gssl_site/deploy/backup.sh

### 2. Update the code

    sudo -u gssl git -C /srv/gssl/app pull

If Part A was skipped, use this pull instead:

    sudo -u gssl git -C /srv/gssl/app pull --ff-only https://github.com/Deep-RB/Green-Spark-Solutions-LTD-Main-site.git main

It asks for a username and password. Give the GitHub username, and for the
password the token from "Before you start". The token must have the code
repository ticked as well.

Either way, this must print `the new code is in`:

    sudo -u gssl git -C /srv/gssl/app merge-base --is-ancestor f4c670c HEAD && echo "the new code is in"

Then release:

    sudo -u gssl /srv/gssl/app/gssl_site/deploy/release.sh
    systemctl reload gssl

`release.sh` stops at the first failure. It migrates, which adds the raw
materials tables and the team photo fields.

### 3. Check the disk

    df -h /srv/gssl/private

- **The photographs and forms need 22 GB free** while they are imported (15.5 GB
  stays).
- **With less, the script still imports every record:** sales, stock, raw
  materials, staff and roles. It skips only the files and says so.
- **To make room for the files, do one of these, then run step 4 again:**
  - in DigitalOcean, Droplet → Resize → a plan with a bigger disk. The disk
    cannot be made smaller again;
  - or attach a Volume of 30 GB or more and mount it at `/srv/gssl/private`.
    Copy what is already there onto the volume first, keep owner `gssl` and
    mode 750, and add it to `/etc/fstab`.

### 4. Run the import

Run it inside `tmux`, so a dropped SSH connection does not stop it. Reattach
with `tmux attach -t import`.

    apt install -y tmux
    tmux new -s import
    /srv/gssl/app/gssl_site/deploy/import_backup.sh OWNER/NAME

- **`OWNER/NAME` is the backup repository's name** from "Before you start".
- **It asks for the token at a hidden prompt.** Paste it there and nowhere
  else.
- **First it downloads the old database, does a dry run, and then the
  import.** It prints what came across. Expect:
  - Clients 200
  - Sales 200
  - Surveys 1383
  - Products 2
  - Raw materials 9
  - Raw material deliveries 5
  - Staff accounts 13, switched off

  Rows already on the server show as "updated" rather than "new". Nothing is
  duplicated, because rows are matched on their old ids.
- **Then it fetches the files, one kind at a time:** client photos,
  installation photos, signed forms, survey photos. Each zip is checked
  against the backup's `SHA256SUMS.txt` before use. The zips are deleted
  before the next kind. This can take an hour.
- **When it finishes, or if it stops, it deletes everything it downloaded.**
  It is safe to run again, for example after a network error or after making
  room on the disk.

### 5. Check it in the console (`/office/`)

- **Sales list:** 200 sales.
- **Product → Products list:** Double Burner Stove 200 and Single Burner Stove
  30 in stock.
- **Product → Raw materials list:** nine parts with their stock, such as
  Double burner 200, Double lid 220 and Chimney 260.
- **Product → Raw material deliveries list:** 5 deliveries.
- **Clients and Surveys lists:** a **PDF Form** button beside Edit and Delete.
  - It opens the signed form, or downloads it on a phone.
  - It is greyed out on a record with no form.
- **Open a survey and go to step 2:** the page does not jump, no calendar
  pops up, and the map shows a blue dot.
- **The Team → Staff accounts list:** 13 accounts from the old system, each in
  the role matching its old one:
  - admin as Office admin;
  - field user as Field officer;
  - field supervisor as Supervisor.

### 6. Have the token deleted

Tell the backup's owner the import is done, so they delete the token on
GitHub now. Do not wait for it to expire.

### 7. Switch on the staff still working

The staff accounts come in **switched off and without passwords**. Nobody can
sign in with them yet. For each person still working at Green Spark, an
administrator opens their account in the console and does two things:
1. sets a password;
2. ticks it active.

Leave the others off. The super admin's own password is not changed by
anyone else.

### Worth knowing

- **15 surveys had a date after the year they were recorded,** such as
  19.09.2035 on a survey entered in 2024. Each now has the year it was
  recorded in. The date as written is kept on the survey under "Anything else
  the questionnaire asked".
- **From now on, a sale takes one of each part its stove uses** from Raw
  materials, and a new delivery adds its parts. The imported history does
  not move stock, so running the import again cannot count it twice.
- **Back up again** once the import is done, and keep `/srv/gssl/private` in
  the backups. The forms and photographs live there now:

      sudo -u gssl /srv/gssl/app/gssl_site/deploy/backup.sh
