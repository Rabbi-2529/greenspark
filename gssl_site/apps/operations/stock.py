"""
A product's stock follows the sales recorded against it.

Recording a sale takes its quantity off the product's "in stock" figure.
Changing the sale's product, quantity or status moves the difference, a
rejected sale gives its units back, and so does deleting one. Restoring a
deleted sale from the trash takes them again.

Sales imported from the old panel never move stock: the stock figure came
over with them, already counting them. ``legacy_id`` is how a sale says it
was imported.

The parts a stove is built from follow the same way. A sale takes one of
each raw material its product goes into, for each unit sold, and gives them
back as it gives back the stove. A delivery of parts adds what it brought,
and changing or deleting it moves the difference. Deliveries imported from
the old panel never move stock either, for the same reason as its sales.

This is done with signals rather than in ``Sale.save()`` because the trash
puts a sale back with ``save_base()``, which skips ``save()`` but still sends
the signals.
"""

from __future__ import annotations

from django.db import transaction
from django.db.models import F
from django.db.models.signals import post_delete, post_save, pre_delete, pre_save
from django.dispatch import receiver

from .models import Product, RawMaterial, RawMaterialDeliveryItem, Sale

REJECTED = "rejected"


def claim_of(product_id, quantity, status, legacy_id) -> tuple[int, int] | None:
    """(product, units) a sale holds against stock, or None."""
    if legacy_id is not None or not product_id or status == REJECTED:
        return None
    return product_id, quantity or 0


def claim(sale) -> tuple[int, int] | None:
    return claim_of(sale.product_id, sale.quantity, sale.status, sale.legacy_id)


def stored_claim(pk) -> tuple[int, int] | None:
    """The claim a sale has as it is in the database now."""
    row = Sale.objects.filter(pk=pk).values_list("product_id", "quantity", "status", "legacy_id").first()
    return claim_of(*row) if row else None


def move(before, after) -> None:
    """Give back what ``before`` held and take what ``after`` holds."""
    if before == after:
        return
    with transaction.atomic():
        if before and before[1]:
            Product.objects.filter(pk=before[0]).update(quantity=F("quantity") + before[1])
            RawMaterial.objects.filter(products=before[0]).update(quantity=F("quantity") + before[1])
        if after and after[1]:
            Product.objects.filter(pk=after[0]).update(quantity=F("quantity") - after[1])
            RawMaterial.objects.filter(products=after[0]).update(quantity=F("quantity") - after[1])


def available_for(sale) -> int | None:
    """
    How many of the sale's product it may take: what is in stock, plus what
    this sale already holds of that product. None when it holds nothing.
    """
    wanted = claim(sale)
    if wanted is None:
        return None
    in_stock = Product.objects.filter(pk=wanted[0]).values_list("quantity", flat=True).first() or 0
    held = stored_claim(sale.pk) if sale.pk else None
    return in_stock + (held[1] if held and held[0] == wanted[0] else 0)


@receiver(pre_save, sender=Sale)
def remember_claim(sender, instance, **kwargs):
    instance._stock_before = stored_claim(instance.pk) if instance.pk else None


@receiver(post_save, sender=Sale)
def follow_sale(sender, instance, **kwargs):
    move(getattr(instance, "_stock_before", None), claim(instance))


@receiver(post_delete, sender=Sale)
def give_back(sender, instance, **kwargs):
    move(claim(instance), None)


# --- Parts delivered ---------------------------------------------------------

def delivered(item) -> tuple[int, int] | None:
    """(raw material, units) a delivered part adds to stock, or None."""
    if not item.material_id or not item.delivery_id:
        return None
    legacy = type(item.delivery).objects.filter(pk=item.delivery_id).values_list(
        "legacy_id", flat=True,
    ).first()
    if legacy is not None:
        return None
    return item.material_id, item.quantity or 0


def receive(before, after) -> None:
    """Take back what ``before`` added and add what ``after`` brings."""
    if before == after:
        return
    with transaction.atomic():
        if before and before[1]:
            RawMaterial.objects.filter(pk=before[0]).update(quantity=F("quantity") - before[1])
        if after and after[1]:
            RawMaterial.objects.filter(pk=after[0]).update(quantity=F("quantity") + after[1])


@receiver(pre_save, sender=RawMaterialDeliveryItem)
def remember_delivered(sender, instance, **kwargs):
    stored = sender.objects.filter(pk=instance.pk).first() if instance.pk else None
    instance._stock_before = delivered(stored) if stored else None


@receiver(post_save, sender=RawMaterialDeliveryItem)
def follow_delivery(sender, instance, **kwargs):
    receive(getattr(instance, "_stock_before", None), delivered(instance))


@receiver(pre_delete, sender=RawMaterialDeliveryItem)
def remember_removed(sender, instance, **kwargs):
    # Asked now: deleting a whole delivery takes its parts first, and by
    # the time each part is gone the delivery may be too.
    instance._stock_before = delivered(instance)


@receiver(post_delete, sender=RawMaterialDeliveryItem)
def take_back(sender, instance, **kwargs):
    receive(getattr(instance, "_stock_before", None), None)
