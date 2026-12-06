"""Create a household month and its planned charges in the caller's transaction."""
import os

from sqlalchemy.dialects.sqlite import insert

from . import models

MONTH_LABELS = {
    "en": ["", "January", "February", "March", "April", "May", "June",
           "July", "August", "September", "October", "November", "December"],
    "fr": ["", "Janvier", "Février", "Mars", "Avril", "Mai", "Juin",
           "Juillet", "Août", "Septembre", "Octobre", "Novembre", "Décembre"],
}


def create_if_missing(db, group, year, number, share, *, backfill=False):
    lang = os.environ.get("APP_LANG", "en").lower()
    labels = MONTH_LABELS.get(lang, MONTH_LABELS["en"])
    period = dict(group_id=group.id, year=year, month=number)
    statement = insert(models.Month.__table__).values(
        **period, label=f"{labels[number]} {year}", user1_share=share,
    ).on_conflict_do_nothing(index_elements=["group_id", "year", "month"])
    if db.execute(statement).rowcount == 0:
        return None

    month = db.query(models.Month).filter_by(**period).one()
    months = db.query(models.Month).filter_by(group_id=group.id)
    previous = months.filter(
        (models.Month.year < year) | ((models.Month.year == year) & (models.Month.month < number))
    ).order_by(models.Month.year.desc(), models.Month.month.desc()).first()
    if previous is None and backfill:
        # Manual backfills historically use the nearest later sheet when no earlier one exists.
        previous = months.filter(
            (models.Month.year > year) | ((models.Month.year == year) & (models.Month.month > number))
        ).order_by(models.Month.year, models.Month.month).first()
    if previous is None:
        return month

    elapsed = 1 if backfill else (year - previous.year) * 12 + number - previous.month
    for charge in previous.charges:
        fields = dict(month_id=month.id, label=charge.label, category=charge.category,
                      payment_type=charge.payment_type)
        if charge.is_recurring:
            db.add(models.Charge(**fields, amount=charge.amount, is_recurring=True,
                                 payment_rule=charge.payment_rule))
        elif charge.installments_left > elapsed:
            amount = charge.installment_amount if charge.installment_amount is not None else charge.amount
            db.add(models.Charge(**fields, amount=amount, installment_amount=charge.installment_amount,
                                 installments_total=charge.installments_total,
                                 installments_left=charge.installments_left - elapsed))
    return month
