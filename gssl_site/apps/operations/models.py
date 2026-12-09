"""
The programme's own records: where it works, who it works with, what it
installs, and what the field teams find when they survey a household.

**This is not website content.** Everything in `apps.content` is words on a
page; everything here is a record of work done, and it is the other half of
the panel Green Spark had before — the Next.js admin at
admin.greensparksolutions.com, whose Region, Client, Survey, Product and
Sales menus these models rebuild. It is a separate app so the line stays
visible: nothing here is rendered on the public site, and nothing here is
seeded.

**Field names are the old panel's own**, not tidier ones. ``no_of_adult_household``
and ``type_of_green_ics_offered`` read oddly, and they stay, because the
records to be imported use them and a rename is one more place an import can
quietly put a number in the wrong column. ``legacy_id`` holds the id each row
had in the old system, so an import can run twice without making everything
twice.

**Where the data is.** It is not here. It lives behind that panel's API —
``/api/divisions/``, ``/api/districts/``, ``/api/upazilas/``, ``/api/regions/``,
``/api/clients/``, ``/api/products/``, ``/api/sales/`` and
``/survey/survey-data/`` — served by the Django app on the droplet
(``ics.greensparksolutions.com``, ``/home/am/code``).
``manage.py import_operations`` takes what those endpoints answer and loads
it; see its help for what to fetch.

**One warning about the survey.** The old panel's survey list shows the 28
columns below, but its questionnaire asks far more than 28 questions, and the
form components use a second set of names for them (``name_english`` beside
``name``, ``house_id``, ``level_of_education``, and so on) — two generations
of the same form in one codebase. These 28 are the ones that can be read off
it with certainty. The rest have to come from the API's own serializer before
anything is imported, which the importer says out loud rather than dropping
them.
"""

from django.db import models

from apps.website.storage import private_storage


class LegacyModel(models.Model):
    """Anything that came, or will come, from the old panel."""

    legacy_id = models.PositiveIntegerField(
        "id in the old panel", null=True, blank=True, unique=True, editable=False,
        help_text="What this row was numbered in the system it came from. It is "
                  "how an import knows this is the same record and not a new one.",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


def validate_signed_form(uploaded) -> None:
    """
    A signed form: a PDF, or a photograph of the paper, as the old panel took
    both. Checked when it arrives, not again on every later save: a file
    already on the server has passed once, or came across from the old one.
    """
    if getattr(uploaded, "_committed", False):
        return
    from apps.website.models import validate_attachment

    validate_attachment(uploaded)


def validate_photo(uploaded) -> None:
    """A photograph from the field, checked the way the gallery's are."""
    if getattr(uploaded, "_committed", False):
        return
    from apps.content.photos import validate_upload

    validate_upload(uploaded)


# What the upload boxes say they take, and offer the phone's camera or files
# for. The checks above are what is enforced; these only describe them.
validate_signed_form.accept = ".pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png"
validate_signed_form.kinds = "PDF, JPG or PNG"
validate_signed_form.max_bytes_setting = "ATTACHMENT_MAX_BYTES"
validate_photo.accept = ".jpg,.jpeg,.png,.webp,image/jpeg,image/png,image/webp"
validate_photo.kinds = "JPG, PNG or WebP"
validate_photo.max_bytes_setting = "UPLOAD_IMAGE_MAX_BYTES"
# A large photograph is made smaller on the phone before it is sent (the
# longest side, in pixels), so it goes on a weak signal: console.js.
# A photographed paper form keeps more, so its writing stays legible.
validate_photo.shrink_to = 1600
validate_signed_form.shrink_to = 2400

# Three photographs to a record, as the old panel had: image 1, 2 and 3.
PHOTOS_PER_RECORD = 3


# --- Where the programme works ----------------------------------------------

class Division(LegacyModel):
    name = models.CharField(max_length=120, unique=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class District(LegacyModel):
    """
    A district of Bangladesh, as the programme's own records use it.

    Not to be confused with ``apps.content.District``, which is the list the
    home page's map lights up. That one is three words on a web page; this one
    is where a household is. They are kept apart on purpose: the map shows ten
    districts Green Spark chose to highlight, and this table will hold every
    district a client has ever been recorded in.
    """

    name = models.CharField(max_length=120)
    division = models.ForeignKey(
        Division, on_delete=models.PROTECT, related_name="districts",
    )

    class Meta:
        ordering = ["division__name", "name"]
        unique_together = [("division", "name")]

    def __str__(self) -> str:
        return self.name


class Upazila(LegacyModel):
    name = models.CharField(max_length=120)
    district = models.ForeignKey(
        District, on_delete=models.PROTECT, related_name="upazilas",
    )
    # The old system keeps the division on the upazila as well as on the
    # district. Implied, but it is in the data, so it is not thrown away.
    division = models.ForeignKey(
        Division, null=True, blank=True, on_delete=models.PROTECT,
        related_name="upazilas",
    )

    class Meta:
        ordering = ["district__name", "name"]
        unique_together = [("district", "name")]

    def __str__(self) -> str:
        return self.name


class Union(LegacyModel):
    """
    A union parishad: the council area under an upazila, and the line on a
    client's or a survey's address between the village and the upazila.

    Those records keep the union as words, the way the old panel's records
    came, so an import never has to match a spelling to a row. This is the
    list their forms offer, by upazila, instead of an empty box to type in.
    """

    name = models.CharField(max_length=120)
    upazila = models.ForeignKey(
        Upazila, on_delete=models.PROTECT, related_name="unions",
    )

    class Meta:
        ordering = ["upazila__name", "name"]
        unique_together = [("upazila", "name")]

    def __str__(self) -> str:
        return self.name


class Village(LegacyModel):
    """
    A village under its union. Like the union, a client keeps its village as
    words; this is the list the client form offers, narrowed to the union
    chosen, as the old panel's village list did.
    """

    name = models.CharField(max_length=120)
    union = models.ForeignKey(Union, on_delete=models.PROTECT, related_name="villages")

    class Meta:
        ordering = ["union__name", "name"]
        unique_together = [("union", "name")]

    def __str__(self) -> str:
        return self.name


class Region(LegacyModel):
    """
    A working area. The old panel stores all three parents on it rather than
    walking up from the upazila, and so does this: an import that had to infer
    them would be inventing the ones a row does not carry.
    """

    name = models.CharField(max_length=120)
    division = models.ForeignKey(
        Division, null=True, blank=True, on_delete=models.PROTECT, related_name="regions",
    )
    district = models.ForeignKey(
        District, null=True, blank=True, on_delete=models.PROTECT, related_name="regions",
    )
    upazila = models.ForeignKey(
        Upazila, null=True, blank=True, on_delete=models.PROTECT, related_name="regions",
    )
    latitude = models.DecimalField(max_digits=14, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=14, decimal_places=6, null=True, blank=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


# --- Who the programme works with -------------------------------------------

SEXES = [("male", "Male"), ("female", "Female"), ("other", "Other")]
COOKING_DEVICES = [
    ("traditional", "Traditional"), ("gas", "Gas"), ("electrical", "Electrical"),
]
COOKING_PLACES = [("indoor", "Indoor"), ("semi_indoor", "Semi indoor"), ("outdoor", "Outdoor")]
# The old panel stored a number and showed a range: "3" was "3-4" times.
TIMES_COOKED = [(1, "1-2"), (2, "2-3"), (3, "3-4")]
FUELS = [("wood_bio_mixed", "Wood / biomass mixed"), ("gas", "Gas")]
ICS_TYPES = [("single", "Single burner"), ("double", "Double burner")]
RECORD_STATUSES = [
    ("created", "Created"), ("pending", "Pending"),
    ("approved", "Approved"), ("rejected", "Rejected"),
]


class Client(LegacyModel):
    """
    A household the programme has registered: who they are, how they cook
    today, and when their stove was collected, installed and is next due to be
    monitored.

    The fields and their choices are the old panel's, written down in its own
    source beside the client table.
    """

    # Who registered them.
    introducer_date = models.DateField("introduced on", null=True, blank=True)
    representative_name = models.CharField(max_length=160, blank=True)
    representative_id = models.CharField(max_length=60, blank=True)
    head_office_location = models.CharField(max_length=200, blank=True)
    area_manager = models.CharField(max_length=160, blank=True)
    field_supervisor = models.CharField(max_length=160, blank=True)
    field_user = models.CharField("field officer", max_length=160, blank=True)

    # The household.
    name = models.CharField(max_length=200)
    date_of_birth = models.DateField(null=True, blank=True)
    national_id = models.CharField("NID", max_length=40, blank=True)
    sex = models.CharField(max_length=10, choices=SEXES, blank=True)

    address = models.CharField(max_length=250, blank=True)
    house_no = models.CharField("house number", max_length=40, blank=True)
    village = models.CharField(max_length=120, blank=True)
    union = models.CharField(max_length=120, blank=True)
    upazila = models.CharField(max_length=120, blank=True)
    word_no = models.CharField("ward", max_length=10, blank=True)
    region = models.ForeignKey(
        Region, null=True, blank=True, on_delete=models.PROTECT, related_name="clients",
    )

    no_of_adult_household = models.IntegerField("adults", null=True, blank=True)
    # Not Positive: one of the two hundred records says -1 children. It is a
    # mistake somebody made in the old panel, and refusing it here would have
    # meant importing 199 households and losing the two hundredth. It comes
    # across as it is, where it can be seen and corrected.
    no_of_children = models.IntegerField("children", null=True, blank=True)
    total_family_members = models.IntegerField(null=True, blank=True)
    age_group_count_0_14 = models.IntegerField("under 15", null=True, blank=True)
    age_group_count_15_59 = models.IntegerField("15 to 59", null=True, blank=True)
    age_group_count_60_plus = models.IntegerField("60 and over", null=True, blank=True)
    family_member_age_group = models.CharField(max_length=120, blank=True)
    home_location_latitude = models.DecimalField(
        "latitude", max_digits=10, decimal_places=6, null=True, blank=True,
    )
    home_location_longitude = models.DecimalField(
        "longitude", max_digits=10, decimal_places=6, null=True, blank=True,
    )

    contact_no_mobile = models.CharField("mobile", max_length=40, blank=True)
    email = models.EmailField(blank=True)

    # How they cook now.
    cooking_device = models.CharField(max_length=20, choices=COOKING_DEVICES, blank=True)
    place_for_cooking = models.CharField(max_length=20, choices=COOKING_PLACES, blank=True)
    type_of_fuel_used = models.CharField(max_length=20, choices=FUELS, blank=True)
    times_cook_per_day = models.PositiveIntegerField(choices=TIMES_COOKED, null=True, blank=True)

    # The stove.
    type_of_green_ics_offered = models.CharField(
        "Green ICS offered", max_length=20, choices=ICS_TYPES, blank=True,
    )
    date_of_collection = models.DateField(null=True, blank=True)
    date_of_installation = models.DateField(null=True, blank=True)
    date_of_scheduled_monitoring = models.DateField(null=True, blank=True)

    status = models.CharField(
        max_length=20, choices=RECORD_STATUSES, default="created", db_index=True,
    )
    is_active = models.BooleanField(default=True)
    device_id = models.CharField(
        max_length=40, blank=True,
        help_text="The tablet or phone the registration was taken on.",
    )
    form_no = models.CharField("form number", max_length=20, blank=True)
    notes = models.TextField("internal notes", blank=True)

    # The paper form the household signed, and their photographs (ClientImage,
    # below). Private, like a survey's: see apps/website/storage.py.
    pdf_file = models.FileField(
        "signed form", upload_to="clients/%Y/%m", blank=True, storage=private_storage,
        validators=[validate_signed_form],
    )

    # What the old system holds that this one has no column for. Nothing is
    # dropped on the way in; see the importer.
    legacy_pdf = models.CharField(
        "signed form, on the old server", max_length=300, blank=True,
        help_text="The address the file had there. The file itself is still on "
                  "that server: copying them over is its own job.",
    )
    legacy_images = models.JSONField(
        "photographs, on the old server", default=list, blank=True,
    )
    extra = models.JSONField(
        "anything else the old panel held", default=dict, blank=True,
    )

    class Meta:
        ordering = ["-created_at", "-pk"]

    def __str__(self) -> str:
        return self.name

    @property
    def household_size(self) -> int | None:
        """Adults and children, when both are known."""
        if self.no_of_adult_household is None and self.no_of_children is None:
            return None
        return (self.no_of_adult_household or 0) + (self.no_of_children or 0)

    @property
    def where(self) -> str:
        parts = [self.village, self.union, self.upazila]
        return ", ".join(part for part in parts if part)


class ClientImage(models.Model):
    """A photograph taken when the household was registered. Private."""

    client = models.ForeignKey(Client, on_delete=models.CASCADE, related_name="images")
    image = models.FileField(
        "photo", upload_to="clients/%Y/%m", storage=private_storage,
        validators=[validate_photo],
    )
    caption = models.CharField(max_length=200, blank=True)
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "pk"]
        verbose_name = "client photo"
        verbose_name_plural = "client photos"

    def __str__(self) -> str:
        return self.caption or self.image.name.rsplit("/", 1)[-1]


# --- What the programme installs --------------------------------------------

class Product(LegacyModel):
    """A stove or other item the programme distributes."""

    title = models.CharField(max_length=160)
    quantity = models.IntegerField(
        "in stock", default=0,
        help_text="How many are on hand. Recording a sale takes its quantity off; "
                  "rejecting or deleting the sale puts it back. Sales imported "
                  "from the old panel do not change it.",
    )
    description = models.TextField(blank=True)

    # The pictures are on the old server until somebody copies them across:
    # the import links rather than copies, the same as it does for a client.
    legacy_images = models.JSONField(
        "photographs, on the old server", default=list, blank=True,
    )
    @property
    def thumbnail(self) -> str:
        """
        The picture the list shows. One uploaded here wins; failing that
        the first one still on the old server, so a product that has not
        had its files copied across is not a blank row.
        """
        photo = next(iter(self.images.all()), None)
        if photo is not None and photo.image:
            return photo.image.url
        return next(iter(self.legacy_images or []), "")
    class Meta:
        ordering = ["title"]

    def __str__(self) -> str:
        return self.title


class ProductImage(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="images")
    image = models.ImageField(upload_to="products/%Y/%m")
    alt = models.CharField("alt text", max_length=200, blank=True)
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "pk"]
        verbose_name = "product photo"
        verbose_name_plural = "product photos"

    def __str__(self) -> str:
        return self.alt or self.image.name.rsplit("/", 1)[-1]


class RawMaterial(models.Model):
    """
    A part a stove is built from: a burner, a lid, a strainer, a chimney.

    The old panel counted nine of them on each stock delivery and worked out
    what was on hand as what had come in, less one of each for every stove
    sold that uses it. Here the figure is kept, and moves the same way: a
    delivery adds to it, and a sale takes one off each part its stove goes
    into.
    """

    name = models.CharField(max_length=120, unique=True)
    quantity = models.IntegerField(
        "in stock", default=0,
        help_text="How many are on hand. A delivery adds to it; a sale takes one off "
                  "for each stove it goes into. Imported deliveries and sales do not "
                  "change it.",
    )
    products = models.ManyToManyField(
        Product, blank=True, related_name="raw_materials", verbose_name="goes into",
        help_text="The stoves that use one of these each.",
    )
    description = models.TextField(blank=True)
    sort_order = models.PositiveIntegerField(default=0)
    # The old panel's name for the part, which is how an import finds it again.
    code = models.CharField(max_length=40, blank=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["sort_order", "name"]

    def __str__(self) -> str:
        return self.name

    @property
    def used_in(self) -> str:
        return ", ".join(product.title for product in self.products.all())


class RawMaterialDelivery(LegacyModel):
    """Parts received into a store, as the old panel's stock deliveries were."""

    received_on = models.DateField("received on")
    product = models.ForeignKey(
        Product, null=True, blank=True, on_delete=models.PROTECT,
        related_name="raw_material_deliveries", verbose_name="for",
        help_text="The stove these parts are for, if they are for one.",
    )
    region = models.ForeignKey(
        Region, null=True, blank=True, on_delete=models.PROTECT,
        related_name="raw_material_deliveries", verbose_name="store",
        help_text="Where they were received.",
    )
    remarks = models.TextField(blank=True)

    class Meta:
        ordering = ["-received_on", "-pk"]
        verbose_name = "raw material delivery"
        verbose_name_plural = "raw material deliveries"

    def __str__(self) -> str:
        return f"Delivery of {self.received_on:%d %b %Y}" if self.received_on else "Delivery"

    @property
    def contents(self) -> str:
        return " · ".join(
            f"{item.material} {item.quantity}" for item in self.items.all() if item.quantity
        )


class RawMaterialDeliveryItem(models.Model):
    """How many of one part a delivery brought."""

    delivery = models.ForeignKey(RawMaterialDelivery, on_delete=models.CASCADE, related_name="items")
    material = models.ForeignKey(RawMaterial, on_delete=models.PROTECT, related_name="deliveries")
    quantity = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["material__sort_order", "material__name", "pk"]
        verbose_name = "part delivered"
        verbose_name_plural = "parts delivered"

    def __str__(self) -> str:
        return f"{self.quantity} × {self.material}"


class Sale(LegacyModel):
    """One stove going to one household."""

    client = models.ForeignKey(
        Client, null=True, blank=True, on_delete=models.PROTECT, related_name="sales",
    )
    product = models.ForeignKey(
        Product, null=True, blank=True, on_delete=models.PROTECT, related_name="sales",
    )
    region = models.ForeignKey(
        Region, null=True, blank=True, on_delete=models.PROTECT, related_name="sales",
    )
    quantity = models.PositiveIntegerField(default=1)
    sold_on = models.DateField(null=True, blank=True)
    price = models.DecimalField(
        max_digits=10, decimal_places=2, null=True, blank=True,
        help_text="In taka. Leave empty for a stove given under the programme.",
    )
    status = models.CharField(
        max_length=20, choices=RECORD_STATUSES, default="created", db_index=True,
    )
    notes = models.TextField("internal notes", blank=True)

    # The stove installation form, in the old panel's own field names.
    form_no = models.CharField("form number", max_length=20, blank=True)
    installation_date = models.DateField("date on the form", null=True, blank=True)
    installer_name = models.CharField(max_length=160, blank=True)
    installer_id = models.CharField("installer ID", max_length=60, blank=True)
    head_office_location = models.CharField(max_length=200, blank=True)
    area_manager = models.CharField(max_length=160, blank=True)
    device_id = models.CharField(
        "device ID", max_length=60, blank=True,
        help_text="The tablet or phone the form was filled in on.",
    )
    installed_area = models.CharField(
        "installed", max_length=20, choices=COOKING_PLACES, blank=True,
    )
    green_ics_serial_no = models.CharField("stove serial number", max_length=50, blank=True)
    ics_code = models.CharField("ICS code", max_length=50, blank=True)
    next_monitoring_date = models.DateField("next monitoring", null=True, blank=True)
    location_latitude = models.DecimalField(
        "latitude", max_digits=14, decimal_places=6, null=True, blank=True,
    )
    location_longitude = models.DecimalField(
        "longitude", max_digits=14, decimal_places=6, null=True, blank=True,
    )
    pdf_file = models.FileField(
        "signed form", upload_to="sales/%Y/%m", blank=True, storage=private_storage,
        validators=[validate_signed_form],
    )
    legacy_pdf = models.CharField(
        "signed form, on the old server", max_length=300, blank=True,
        help_text="The address the file had there. The file itself is still on "
                  "that server: copying them over is its own job.",
    )
    legacy_images = models.JSONField(
        "photographs, on the old server", default=list, blank=True,
    )

    class Meta:
        ordering = ["-sold_on", "-pk"]

    def clean(self):
        """A sale cannot take more of a product than is in stock."""
        from django.core.exceptions import ValidationError

        from .stock import available_for

        available = available_for(self)
        if available is not None and (self.quantity or 0) > available:
            raise ValidationError({
                "quantity": f"Only {max(available, 0)} of {self.product} in stock. Lower "
                            "the quantity, or update the stock on the product first.",
            })

    def __str__(self) -> str:
        product = self.product.title if self.product else "A product"
        client = self.client.name if self.client else "a household"
        return f"{product} — {client}"


class SaleImage(models.Model):
    """A photograph of the stove once installed. Private."""

    sale = models.ForeignKey(Sale, on_delete=models.CASCADE, related_name="images")
    image = models.FileField(
        "photo", upload_to="sales/%Y/%m", storage=private_storage,
        validators=[validate_photo],
    )
    caption = models.CharField(max_length=200, blank=True)
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "pk"]
        verbose_name = "installation photo"
        verbose_name_plural = "installation photos"

    def __str__(self) -> str:
        return self.caption or self.image.name.rsplit("/", 1)[-1]


# --- What the field teams find ----------------------------------------------

class Survey(LegacyModel):
    """
    One household survey.

    These are the columns the old panel's survey list shows. Its questionnaire
    asks more than this — see the module docstring — and the rest have to come
    from the API before they can be stored, rather than be guessed at from the
    names of the form's components.

    The answers that are plainly numbers are stored as numbers; everything
    else is text, because a survey answer that was typed in a box is text and
    turning it into a choice list without seeing the choices would lose
    whatever did not fit.
    """

    name = models.CharField("household", max_length=200)
    household_address = models.CharField("address", max_length=250, blank=True)
    union = models.CharField(max_length=120, blank=True)
    upazila = models.CharField(max_length=120, blank=True)
    survey_date = models.DateField("surveyed on", null=True, blank=True)
    surveyor_name = models.CharField("surveyor", max_length=160, blank=True)

    # Fourteen digits, not ten: one survey of the 1383 records a longitude of
    # 8999476, which is 89.99476 with the point lost. Refusing it would have
    # stopped the import; holding it lets somebody find and fix it.
    latitude = models.DecimalField(max_digits=14, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=14, decimal_places=6, null=True, blank=True)

    total_family_members = models.PositiveIntegerField(null=True, blank=True)
    total_female_members = models.PositiveIntegerField(null=True, blank=True)
    total_male_members = models.PositiveIntegerField(null=True, blank=True)
    family_members_age_group = models.CharField(max_length=250, blank=True)

    cooking_device_types = models.CharField(max_length=250, blank=True)
    place_for_cooking = models.CharField(max_length=120, blank=True)
    type_of_fuel_used = models.CharField(max_length=250, blank=True)
    quantity_fuel_month = models.CharField("fuel used a month", max_length=120, blank=True)
    baseline_fuel_procurement = models.CharField(max_length=250, blank=True)
    other_fuel = models.CharField(max_length=250, blank=True)
    quantity_other_fuel = models.CharField(max_length=120, blank=True)
    distance_to_collect_fuel = models.CharField(max_length=120, blank=True)
    time_spent_collecting_fuel = models.CharField(max_length=120, blank=True)
    enough_fuel = models.CharField(
        "able to collect enough fuel", max_length=250, blank=True,
    )
    stove_burning_hours = models.CharField(max_length=120, blank=True)
    purchase_frequency = models.CharField(max_length=120, blank=True)
    estimated_monthly_spending = models.CharField(max_length=120, blank=True)
    main_source_of_income = models.CharField(max_length=200, blank=True)
    # Text, not a number: the answers are "2-3", "3-4", "1-2". Storing it as
    # a number would have emptied this column for all 1383 of them.
    meals_cooked_per_day = models.CharField(max_length=20, blank=True, default="")
    other_stove_usage = models.CharField(max_length=250, blank=True)
    ash_disposal_method = models.CharField(max_length=250, blank=True)

    form_no = models.IntegerField("form number", null=True, blank=True)
    serial_no = models.IntegerField("serial number", null=True, blank=True)

    client = models.ForeignKey(
        Client, null=True, blank=True, on_delete=models.SET_NULL, related_name="surveys",
        help_text="The household this survey is about, once they are registered.",
    )
    region = models.ForeignKey(
        Region, null=True, blank=True, on_delete=models.PROTECT, related_name="surveys",
    )

    # A survey is about a named household at a known address, and its
    # photographs are of their kitchen: personal, not public. Both go where
    # the grievance attachments go -- outside MEDIA_ROOT, with no URL, handed
    # over by the console. See apps/website/storage.py.
    pdf_file = models.FileField(
        "signed form", upload_to="surveys/%Y/%m", blank=True, storage=private_storage,
        validators=[validate_signed_form],
    )
    legacy_pdf = models.CharField(
        "signed form, on the old server", max_length=300, blank=True,
        help_text="The address the file had there. The file itself is still on "
                  "that server: copying them over is its own job.",
    )
    legacy_images = models.JSONField(
        "photographs, on the old server", default=list, blank=True,
    )
    extra = models.JSONField(
        "answers with no column of their own", default=dict, blank=True,
        help_text="Everything the questionnaire asked that this table has no field "
                  "for. The importer puts them here rather than dropping them.",
    )

    class Meta:
        ordering = ["-survey_date", "-pk"]
        verbose_name = "survey"
        verbose_name_plural = "surveys"

    def __str__(self) -> str:
        return f"{self.name} — {self.survey_date or 'no date'}"

    @property
    def where(self) -> str:
        parts = [self.household_address, self.union, self.upazila]
        return ", ".join(part for part in parts if part)


class SurveyImage(models.Model):
    """A photograph taken during a survey. Private, like the form itself."""

    survey = models.ForeignKey(Survey, on_delete=models.CASCADE, related_name="images")
    image = models.FileField(
        "photo", upload_to="surveys/%Y/%m", storage=private_storage,
        validators=[validate_photo],
    )
    caption = models.CharField(max_length=200, blank=True)
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "pk"]
        verbose_name = "survey photo"
        verbose_name_plural = "survey photos"

    def __str__(self) -> str:
        return self.caption or self.image.name.rsplit("/", 1)[-1]
