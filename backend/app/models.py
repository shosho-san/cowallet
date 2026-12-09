import secrets
from datetime import datetime

from sqlalchemy import JSON, Column, Integer, String, Float, Boolean, ForeignKey, UniqueConstraint, LargeBinary, DateTime
from sqlalchemy.orm import foreign, relationship, remote

from .database import Base
from .bank_categories import category_group, SUBCATEGORIES


class User(Base):
    __tablename__ = "users"

    id            = Column(Integer, primary_key=True, index=True)
    username      = Column(String, unique=True, index=True, nullable=False)
    display_name  = Column(String, nullable=True)
    password_hash = Column(String, nullable=False)
    # Clé de session, recopiée dans chaque jeton : la changer déconnecte tous les appareils du compte
    session_key   = Column(String, nullable=True, default=lambda: secrets.token_hex(16))
    # 4 derniers chiffres de sa ou ses cartes (« 4242 » ou « 4242,1234 ») : « Carte de Camille » sur les transactions
    card_digits   = Column(String, nullable=True)
    # Notifications choisies (valables sur tous ses appareils) : activité du couple, banque, rappel du 28
    notif_partner  = Column(Boolean, default=True, nullable=False, server_default="1")
    notif_bank     = Column(Boolean, default=True, nullable=False, server_default="1")
    notif_reminder = Column(Boolean, default=True, nullable=False, server_default="1")
    notif_budget   = Column(Boolean, default=True, nullable=False, server_default="1")

    def get_display_name(self):
        return self.display_name if self.display_name else self.username


class PasskeyCredential(Base):
    __tablename__ = "passkey_credentials"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    credential_id = Column(LargeBinary, nullable=False, unique=True)
    public_key = Column(LargeBinary, nullable=False)
    sign_count = Column(Integer, nullable=False, default=0)
    name = Column(String(60), nullable=False)
    transports = Column(String, nullable=False, default="[]")
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class WebAuthnChallenge(Base):
    __tablename__ = "webauthn_challenges"

    id = Column(String(64), primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    purpose = Column(String(32), nullable=False)
    challenge = Column(LargeBinary, nullable=True)
    expires_at = Column(DateTime, nullable=False)


class RegistrationSlot(Base):
    __tablename__ = "registration_slots"

    id = Column(Integer, primary_key=True)
    consumed = Column(Boolean, nullable=False)
    code_hash = Column(String(64), unique=True, nullable=True)


class AppConfig(Base):
    """Stockage clé/valeur pour la configuration applicative."""
    __tablename__ = "app_config"

    key   = Column(String, primary_key=True)
    value = Column(String, nullable=False)


class Group(Base):
    __tablename__ = "groups"

    id            = Column(Integer, primary_key=True, index=True)
    name          = Column(String, nullable=False, default="My budget")
    invite_code   = Column(String, unique=True, nullable=False)
    default_share = Column(Integer, default=50)
    currency      = Column(String, nullable=False, default="EUR")
    user1_id      = Column(Integer, ForeignKey("users.id"), nullable=False)
    user2_id      = Column(Integer, ForeignKey("users.id"), nullable=True)

    user1           = relationship("User", foreign_keys=[user1_id])
    user2           = relationship("User", foreign_keys=[user2_id])
    months           = relationship("Month", back_populates="group", cascade="all, delete-orphan")
    recurring_references = relationship("RecurringReference", cascade="all, delete-orphan")
    merchant_aliases = relationship("MerchantAlias", cascade="all, delete-orphan")
    mandate_notes = relationship("MandateNote", cascade="all, delete-orphan")
    repayments = relationship("PersonalRepayment", cascade="all, delete-orphan")
    settlement_events = relationship("SettlementEvent", cascade="all, delete-orphan")
    categories       = relationship("Category", back_populates="group", cascade="all, delete-orphan")
    payment_methods  = relationship("PaymentMethod", back_populates="group", cascade="all, delete-orphan")


class Category(Base):
    __tablename__ = "categories"

    id         = Column(Integer, primary_key=True, index=True)
    group_id   = Column(Integer, ForeignKey("groups.id"), nullable=True)
    name       = Column(String, nullable=False)
    icon       = Column(String, nullable=False, default="📦")
    color      = Column(String, nullable=False, default="#94a3b8")
    sort_order = Column(Integer, default=0)

    @property
    def budget_group(self):
        return category_group(self.name)

    @property
    def subcategories(self):
        return SUBCATEGORIES.get(self.name, ())

    archived = Column(Boolean, nullable=False, default=False, server_default="0")

    group = relationship("Group", back_populates="categories")


class PaymentMethod(Base):
    __tablename__ = "payment_methods"

    id         = Column(Integer, primary_key=True, index=True)
    group_id   = Column(Integer, ForeignKey("groups.id"), nullable=True)
    name       = Column(String, nullable=False)
    sort_order = Column(Integer, default=0)

    group = relationship("Group", back_populates="payment_methods")


class Month(Base):
    __tablename__ = "months"
    __table_args__ = (UniqueConstraint("group_id", "year", "month", name="uq_group_year_month"),)

    id = Column(Integer, primary_key=True, index=True)
    group_id = Column(Integer, ForeignKey("groups.id"), nullable=True)
    label = Column(String, nullable=False)
    year = Column(Integer, nullable=False)
    month = Column(Integer, nullable=False)
    user1_share = Column(Integer, default=50)
    user1_transferred = Column(Boolean, default=False)
    user2_transferred = Column(Boolean, default=False)
    validated_by      = Column(Integer, ForeignKey("users.id"), nullable=True)

    group             = relationship("Group", back_populates="months")
    contribution_targets = relationship("ContributionTarget", cascade="all, delete-orphan")
    charges           = relationship("Charge", back_populates="month", cascade="all, delete-orphan")
    bank_transactions = relationship("BankTransaction", back_populates="month", cascade="all, delete-orphan")


class ContributionTarget(Base):
    __tablename__ = "contribution_targets"
    month_id = Column(Integer, ForeignKey("months.id", ondelete="CASCADE"), primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    cents = Column(Integer, nullable=False)


class Charge(Base):
    __tablename__ = "charges"

    id                 = Column(Integer, primary_key=True, index=True)
    month_id           = Column(Integer, ForeignKey("months.id"), nullable=False)
    label              = Column(String, nullable=False)
    amount             = Column(Float, nullable=False)
    payment_ref        = Column(String)
    payment_rule       = Column(String)
    actual_amount      = Column(Float, nullable=True)
    category           = Column(String, nullable=False)
    payment_type       = Column(String, nullable=True)
    is_recurring       = Column(Boolean, default=False)
    paid_by            = Column(Integer, ForeignKey("users.id"), nullable=True)
    installments_total = Column(Integer, default=1, nullable=False, server_default="1")
    installments_left  = Column(Integer, default=1, nullable=False, server_default="1")
    # En plusieurs fois : montant des échéances après la 1re (qui porte le centime de reste), recopié
    # dans les mois créés plus tard. None : toutes les échéances valent `amount`.
    installment_amount = Column(Float, nullable=True)
    note               = Column(String, nullable=True)

    month        = relationship("Month", back_populates="charges")
    paid_by_user = relationship("User", foreign_keys=[paid_by])


class BudgetEntry(Base):
    """Entrée de budget personnel (revenus, dépenses perso, investissements)."""
    __tablename__ = "budget_entries"

    id         = Column(Integer, primary_key=True, index=True)
    user_id    = Column(Integer, ForeignKey("users.id"), nullable=False)
    type       = Column(String, nullable=False)   # "income" | "expense" | "investment"
    label      = Column(String, nullable=False)
    amount     = Column(Float, nullable=False)
    category   = Column(String, nullable=True)
    sort_order = Column(Integer, default=0)

    payment_plan = Column(JSON(none_as_null=True), nullable=True)

    user = relationship("User", foreign_keys=[user_id])


class PushSubscription(Base):
    """Subscription Web Push d'un utilisateur sur un appareil."""
    __tablename__ = "push_subscriptions"

    id       = Column(Integer, primary_key=True, index=True)
    user_id  = Column(Integer, ForeignKey("users.id"), nullable=False)
    endpoint = Column(String, nullable=False, unique=True)
    p256dh   = Column(String, nullable=False)
    auth     = Column(String, nullable=False)

    user = relationship("User", foreign_keys=[user_id])


class RecurringReference(Base):
    __tablename__ = "recurring_references"
    group_id = Column(Integer, ForeignKey("groups.id"), primary_key=True)
    reference = Column(String(100), primary_key=True)
    note = Column(String(300), nullable=False)


class MerchantAlias(Base):
    __tablename__ = "merchant_aliases"
    group_id = Column(Integer, ForeignKey("groups.id"), primary_key=True)
    merchant_key = Column(String, primary_key=True)
    alias = Column(String(100), nullable=False)


class MandateNote(Base):
    __tablename__ = "mandate_notes"
    group_id = Column(Integer, ForeignKey("groups.id"), primary_key=True)
    creditor_id = Column(String(35), primary_key=True)
    mandate_ref = Column(String(35), primary_key=True)
    note = Column(String(300), nullable=False)


class BankTransaction(Base):
    """Transaction bancaire importée depuis Salt Edge, liée à un mois."""
    __tablename__ = "bank_transactions"

    id           = Column(Integer, primary_key=True, index=True)
    month_id     = Column(Integer, ForeignKey("months.id"), nullable=False)
    saltedge_id  = Column(String, nullable=False, unique=True)
    date         = Column(String, nullable=False)   # YYYY-MM-DD
    description  = Column(String, nullable=False)
    amount       = Column(Float, nullable=False)    # Positif = dépense, négatif = remboursement reçu
    category     = Column(String, nullable=True)    # Null = non catégorisée
    account_name = Column(String, nullable=True)
    is_card      = Column(Boolean, nullable=False, default=False)
    is_refund = Column(Boolean, nullable=False, default=False, server_default="0")
    budget_detail = Column(String)
    counterpart_account = Column(String)

    @property
    def outside_budget(self):
        if self.is_professional:
            return True
        if self.paypal_purchase_id and self.paypal_purchase and self.paypal_purchase.is_professional:
            return True
        return bool(self.amount < 0 and self.refund_for and self.refund_purchase
                    and self.refund_purchase.is_professional)

    @property
    def is_expense_booking(self):
        return not self.paypal_purchase_id and not self.transfer_id and category_group(self.category) == "expense"

    @property
    def counts_as_spending(self):
        return self.is_expense_booking and not self.outside_budget

    reimbursement_case = Column(JSON(none_as_null=True), nullable=True)
    is_professional = Column(Boolean, nullable=False, default=False, server_default="0")
    # Lignes suivantes du libellé de la banque, quand elles disent quelque chose (motif, détail d'une échéance)
    detail        = Column(String, nullable=True)
    # Note libre du couple (« Canapé, 2e échéance sur 4 ») : la banque ne dit pas à qui va un prélèvement PayPal
    note          = Column(String, nullable=True)
    # Paiement par carte : 4 derniers chiffres et vraie date d'achat (la banque enregistre 1 à 3 jours plus tard)
    paypal_details = Column(JSON(none_as_null=True), nullable=True)
    bank_details  = Column(JSON(none_as_null=True), nullable=True)
    card_last4    = Column(String, nullable=True)
    purchase_date = Column(String, nullable=True)

    contribution_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    expense_type = Column(String, nullable=True)
    expense_beneficiary_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    expense_share = Column(Integer, nullable=True)
    refund_for = Column(String, nullable=True)  # stable purchase import identifier

    refund_purchase = relationship("BankTransaction", uselist=False, viewonly=True,
                                   primaryjoin=lambda: foreign(BankTransaction.refund_for) == remote(BankTransaction.saltedge_id))

    source_account_key = Column(String(64))
    source_provider = Column(String)
    source_currency = Column(String)
    source_user_id = Column(Integer)
    transfer_id = Column(String, unique=True)
    transfer = Column(JSON(none_as_null=True))
    paypal_id = Column(String, unique=True)
    paypal_purchase_id = Column(Integer, ForeignKey("bank_transactions.id"), index=True)
    paypal_slot = Column(Integer)
    paypal_wallet_key = Column(String)
    paypal_installments = relationship("BankTransaction", foreign_keys=[paypal_purchase_id],
                                       back_populates="paypal_purchase")
    paypal_purchase = relationship("BankTransaction", remote_side=[id], foreign_keys=[paypal_purchase_id],
                                   back_populates="paypal_installments")
    paypal_date = Column(String)
    bank_label = Column(String)
    transaction_label = Column(String(100))

    month = relationship("Month", back_populates="bank_transactions")


    def absorb_expense(self, other, db):
        if self.expense_type is None:
            self.expense_type = other.expense_type
            self.expense_beneficiary_id = other.expense_beneficiary_id
        if self.expense_share is None:
            self.expense_share = other.expense_share
        self.transaction_label = self.transaction_label or other.transaction_label
        if other.reimbursement_case:
            inherited = other.reimbursement_case
            current = self.reimbursement_case or {}
            history = {entry["id"]: entry for entry in inherited.get("history", []) + current.get("history", [])}
            combined = {**inherited, **current}
            combined.update(history=list(history.values()), version=max(inherited.get("version", 0), current.get("version", 0)) + 1)
            self.reimbursement_case = combined
        self.refund_for = self.refund_for or other.refund_for
        db.query(BankTransaction).filter_by(refund_for=other.saltedge_id).update(
            {BankTransaction.refund_for: self.saltedge_id}, synchronize_session=False)

    def absorb_manual_sources(self, other):
        sources = self.manual_sources
        while other.manual_sources:
            sources.append(other.manual_sources.pop())

    manual_sources = relationship("ManualSource", cascade="all, delete-orphan", order_by="ManualSource.id")


class ManualSource(Base):
    __tablename__ = "manual_transaction_sources"
    id = Column(Integer, primary_key=True)
    transaction_id = Column(Integer, ForeignKey("bank_transactions.id"), nullable=False, index=True)
    import_id = Column(String, nullable=False, unique=True)
    original = Column(JSON, nullable=False)


class BankConnection(Base):
    """Connexion bancaire d'un utilisateur via Salt Edge."""
    __tablename__ = "bank_connections"

    id                     = Column(Integer, primary_key=True, index=True)
    user_id                = Column(Integer, ForeignKey("users.id"), nullable=False)
    saltedge_customer_id   = Column(String, nullable=False)
    saltedge_connection_id = Column(String, nullable=True)
    provider_name          = Column(String, nullable=True)
    provider_code          = Column(String, nullable=True)
    status                 = Column(String, default="pending")  # pending | active | expired | error
    # Connexion en attente : jeton « state » envoyé à la banque et heure de départ (« jeton|horodatage »)
    display_name = Column(String(80), nullable=True)
    replaces_id = Column(Integer, nullable=True)
    oauth_state            = Column(String, nullable=True)

    user     = relationship("User", foreign_keys=[user_id])
    accounts = relationship("BankAccount", back_populates="connection", cascade="all, delete-orphan")


class BankAccount(Base):
    """Compte bancaire rattaché à une connexion Salt Edge."""
    __tablename__ = "bank_accounts"

    id                   = Column(Integer, primary_key=True, index=True)
    connection_id        = Column(Integer, ForeignKey("bank_connections.id"), nullable=False)
    profile_key = Column(String(64), default=lambda: secrets.token_hex(16), nullable=False)
    saltedge_account_id  = Column(String, nullable=False)
    name                 = Column(String, nullable=False)
    nature               = Column(String, nullable=True)   # account | card | savings | …
    currency             = Column(String, default="EUR")
    enabled              = Column(Boolean, default=True)

    connection = relationship("BankConnection", back_populates="accounts")


class BankOwner(Base):
    __tablename__ = "bank_owners"
    group_id = Column(Integer, ForeignKey("groups.id", ondelete="CASCADE"), primary_key=True)
    provider_key = Column(String(200), primary_key=True)
    provider_name = Column(String(200), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)


class BankAccountLink(Base):
    __tablename__ = "bank_account_links"
    group_id = Column(Integer, ForeignKey("groups.id", ondelete="CASCADE"), primary_key=True)
    first_key = Column(String(64), primary_key=True)
    second_key = Column(String(64), primary_key=True)
    kind = Column(String(12), nullable=False)
    created_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    account_labels = Column(JSON, nullable=False)


class BankAccountProfile(Base):
    __tablename__ = "bank_account_profiles"
    group_id = Column(Integer, ForeignKey("groups.id", ondelete="CASCADE"), primary_key=True)
    account_key = Column(String(64), primary_key=True)
    nickname = Column(String(80), nullable=False, default="")
    profile = Column(String(24), nullable=False, default="auto")


class PersonalRepayment(Base):
    __tablename__ = "personal_repayments"
    __table_args__ = (UniqueConstraint("group_id", "request_key"),
                      UniqueConstraint("group_id", "transfer_key"))
    id = Column(Integer, primary_key=True)
    group_id = Column(Integer, ForeignKey("groups.id"), nullable=False, index=True)
    request_key = Column(String(36), nullable=False)
    debtor = Column(Integer, ForeignKey("users.id"), nullable=False)
    recipient = Column(Integer, ForeignKey("users.id"), nullable=False)
    cents = Column(Integer, nullable=False)
    date = Column(String(10), nullable=False)
    currency = Column(String(3), nullable=False)
    transfer_key = Column(String)
    voided = Column(Boolean, nullable=False, default=False)


class SettlementEvent(Base):
    __tablename__ = "settlement_events"
    id = Column(Integer, primary_key=True)
    group_id = Column(Integer, ForeignKey("groups.id"), nullable=False, index=True)
    actor = Column(Integer, ForeignKey("users.id"), nullable=False)
    recorded_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    action = Column(String, nullable=False)
    details = Column(JSON, nullable=False)
