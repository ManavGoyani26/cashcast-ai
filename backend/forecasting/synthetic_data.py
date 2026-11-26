from __future__ import annotations

from datetime import date, timedelta
import numpy as np

from backend.api.schemas import (
    BusinessDataset,
    BusinessProfile,
    Invoice,
    RecurringItem,
    Transaction,
)

AS_OF_DATE = date(2026, 11, 25)


def _generate_agency_dataset(as_of: date = AS_OF_DATE) -> BusinessDataset:
    rng = np.random.default_rng(101)
    start_date = as_of - timedelta(days=395)  # ~13 months history

    transactions: list[Transaction] = []
    invoices: list[Invoice] = []
    tx_idx = 1
    inv_idx = 1

    # Clients and revenue concentration (~45% MapleLeaf Retail Group)
    clients = [
        ("MapleLeaf Retail Group", True, 12500.0, 16500.0, 11),
        ("Harbourview Tech", False, 6500.0, 9500.0, 6),
        ("Aurora Health", False, 5200.0, 7800.0, 4),
        ("Cedar & Co.", False, 3800.0, 5800.0, 8),
    ]

    # Seasonal multipliers by month (strong Q4 & Spring, softer Jan/Jul/Aug)
    seasonality = {
        1: 0.78, 2: 0.90, 3: 1.02, 4: 1.08, 5: 1.12, 6: 1.00,
        7: 0.84, 8: 0.85, 9: 1.06, 10: 1.14, 11: 1.18, 12: 1.05,
    }

    # Generate 13 months of historical invoices & paid inflows
    cur_month = date(start_date.year, start_date.month, 1)
    while cur_month <= as_of:
        s_mult = seasonality[cur_month.month]
        for cname, is_big, low_amt, high_amt, mean_delay in clients:
            # MapleLeaf billed monthly; smaller clients billed ~65% of months
            if not is_big and rng.random() > 0.68:
                continue
            issue_day = int(rng.integers(1, 14))
            issue_dt = cur_month + timedelta(days=issue_day - 1)
            if issue_dt > as_of - timedelta(days=2):
                continue

            terms = 30 if is_big else 21
            due_dt = issue_dt + timedelta(days=terms)
            amt = round(float(rng.uniform(low_amt, high_amt) * s_mult), 2)

            # Determine payment delay (gamma-like positive skew, sometimes early by 2 days)
            raw_delay = int(round(rng.gamma(shape=2.2, scale=max(2.0, mean_delay / 2.2)) - 2))
            paid_dt = due_dt + timedelta(days=raw_delay)

            if paid_dt <= as_of:
                status = "paid"
                invoices.append(
                    Invoice(
                        id=f"AG-INV-{inv_idx:03d}",
                        client_name=cname,
                        issue_date=issue_dt,
                        due_date=due_dt,
                        amount=amt,
                        status=status,
                        paid_date=paid_dt,
                        payment_terms_days=terms,
                        is_biggest_client=is_big,
                    )
                )
                transactions.append(
                    Transaction(
                        id=f"AG-TX-{tx_idx:04d}",
                        date=paid_dt,
                        description=f"Invoice payment - {cname} (AG-INV-{inv_idx:03d})",
                        amount=amt,
                        category="Client Revenue",
                        counterparty=cname,
                        is_recurring=is_big,
                        transaction_type="income",
                    )
                )
                tx_idx += 1
                inv_idx += 1

        # Next month
        if cur_month.month == 12:
            cur_month = date(cur_month.year + 1, 1, 1)
        else:
            cur_month = date(cur_month.year, cur_month.month + 1, 1)

    # Open / overdue collectible invoices as of AS_OF_DATE (explicitly crafted for clear 6-week story)
    open_invs = [
        Invoice(
            id=f"AG-INV-{inv_idx:03d}",
            client_name="MapleLeaf Retail Group",
            issue_date=as_of - timedelta(days=17),
            due_date=as_of + timedelta(days=13),  # Dec 8
            amount=18500.00,
            status="open",
            paid_date=None,
            payment_terms_days=30,
            is_biggest_client=True,
        ),
        Invoice(
            id=f"AG-INV-{inv_idx + 1:03d}",
            client_name="Harbourview Tech",
            issue_date=as_of - timedelta(days=3),
            due_date=as_of + timedelta(days=18),  # Dec 13
            amount=7200.00,
            status="open",
            paid_date=None,
            payment_terms_days=21,
            is_biggest_client=False,
        ),
        Invoice(
            id=f"AG-INV-{inv_idx + 2:03d}",
            client_name="Cedar & Co.",
            issue_date=as_of - timedelta(days=25),
            due_date=as_of - timedelta(days=4),  # Overdue Nov 21
            amount=4800.00,
            status="overdue",
            paid_date=None,
            payment_terms_days=21,
            is_biggest_client=False,
        ),
    ]
    invoices.extend(open_invs)

    # Historical recurring & one-time expenses
    d = start_date
    # Biweekly payroll aligned so next payroll is Dec 4, 2026 (9 days after Nov 25 -> last was Nov 20)
    payroll_anchor = as_of - timedelta(days=5)  # Nov 20
    p_dt = payroll_anchor
    while p_dt >= start_date:
        transactions.append(
            Transaction(
                id=f"AG-TX-{tx_idx:04d}",
                date=p_dt,
                description="Biweekly Payroll (4 team members)",
                amount=-9400.00,
                category="Payroll",
                counterparty="Northstar Payroll",
                is_recurring=True,
                transaction_type="payroll",
            )
        )
        tx_idx += 1
        p_dt -= timedelta(days=14)

    # Monthly rent, software, discretionary marketing & quarterly HST
    m_cur = date(start_date.year, start_date.month, 1)
    while m_cur <= as_of:
        transactions.append(
            Transaction(
                id=f"AG-TX-{tx_idx:04d}",
                date=m_cur,
                description="Studio Office Rent",
                amount=-3800.00,
                category="Rent & Facilities",
                counterparty="Mile End Properties",
                is_recurring=True,
                transaction_type="rent",
            )
        )
        tx_idx += 1

        saas_dt = min(as_of, m_cur + timedelta(days=9))
        if saas_dt <= as_of:
            transactions.append(
                Transaction(
                    id=f"AG-TX-{tx_idx:04d}",
                    date=saas_dt,
                    description="Creative Cloud, Analytics & SaaS Stack",
                    amount=-1250.00,
                    category="Software & Subscriptions",
                    counterparty="SaaS Vendors",
                    is_recurring=True,
                    transaction_type="discretionary",
                )
            )
            tx_idx += 1

        # Freelance contractor & ad production cost (variable)
        if m_cur + timedelta(days=16) <= as_of:
            freelance_amt = round(float(rng.uniform(1400, 3200)), 2)
            transactions.append(
                Transaction(
                    id=f"AG-TX-{tx_idx:04d}",
                    date=m_cur + timedelta(days=16),
                    description="Freelance Design & Media Production",
                    amount=-freelance_amt,
                    category="Contractors",
                    counterparty="Freelance Network",
                    is_recurring=False,
                    transaction_type="supplier",
                )
            )
            tx_idx += 1

        # Quarterly HST/QST remittance (Mar 15, Jun 15, Sep 15)
        if m_cur.month in (3, 6, 9) and m_cur + timedelta(days=14) <= as_of:
            transactions.append(
                Transaction(
                    id=f"AG-TX-{tx_idx:04d}",
                    date=m_cur + timedelta(days=14),
                    description="Quarterly GST/HST Remittance",
                    amount=-6100.00,
                    category="Taxes",
                    counterparty="CRA / Revenu Quebec",
                    is_recurring=True,
                    transaction_type="tax",
                )
            )
            tx_idx += 1

        if m_cur.month == 12:
            m_cur = date(m_cur.year + 1, 1, 1)
        else:
            m_cur = date(m_cur.year, m_cur.month + 1, 1)

    # One-time laptop upgrade 4 months ago
    transactions.append(
        Transaction(
            id=f"AG-TX-{tx_idx:04d}",
            date=as_of - timedelta(days=118),
            description="Workstation Upgrade (One-time)",
            amount=-3450.00,
            category="Equipment",
            counterparty="Apple Canada",
            is_recurring=False,
            transaction_type="equipment",
        )
    )

    transactions.sort(key=lambda t: t.date)
    # Calibrate opening balance so current cash as of AS_OF_DATE is CAD 17,200.00
    net_hist = sum(t.amount for t in transactions)
    target_current_cash = 17200.00
    opening_cash = round(target_current_cash - net_hist, 2)

    recurring_items = [
        RecurringItem(
            id="AG-REC-01",
            name="Biweekly Team Payroll",
            direction="outflow",
            amount=9400.00,
            cadence="biweekly",
            next_date=as_of + timedelta(days=9),  # Dec 4
            category="Payroll",
            counterparty="Northstar Payroll",
            is_discretionary=False,
            confidence=1.0,
        ),
        RecurringItem(
            id="AG-REC-02",
            name="Studio Office Rent",
            direction="outflow",
            amount=3800.00,
            cadence="monthly",
            next_date=date(2026, 12, 1),
            category="Rent & Facilities",
            counterparty="Mile End Properties",
            is_discretionary=False,
            confidence=1.0,
        ),
        RecurringItem(
            id="AG-REC-03",
            name="Quarterly GST/HST Remittance",
            direction="outflow",
            amount=6200.00,
            cadence="quarterly",
            next_date=date(2026, 12, 15),
            category="Taxes",
            counterparty="CRA / Revenu Quebec",
            is_discretionary=False,
            confidence=1.0,
        ),
        RecurringItem(
            id="AG-REC-04",
            name="Software, Ads & Discretionary Perks",
            direction="outflow",
            amount=1650.00,
            cadence="monthly",
            next_date=date(2026, 12, 10),
            category="Software & Discretionary",
            counterparty="SaaS & Media Vendors",
            is_discretionary=True,
            confidence=1.0,
        ),
        RecurringItem(
            id="AG-REC-05",
            name="MapleLeaf Next Retainer (Unbilled Future)",
            direction="inflow",
            amount=10800.00,
            cadence="monthly",
            # Scheduled after current open invoice cycle so zero double-counting
            next_date=date(2026, 12, 28),
            category="Client Revenue",
            counterparty="MapleLeaf Retail Group",
            is_discretionary=False,
            confidence=0.72,
        ),
    ]

    profile = BusinessProfile(
        id="agency",
        name="Northstar Creative Co.",
        industry="Marketing Agency",
        description=(
            "6-person creative & performance marketing agency in CAD. Heavy revenue concentration "
            "in MapleLeaf Retail Group (~45%) with lumpy project payments and biweekly payroll."
        ),
        currency="CAD",
        as_of_date=as_of,
        opening_cash_balance=opening_cash,
        default_minimum_reserve=8000.00,
        is_synthetic=True,
        data_source_label="Synthetic Demonstration Data (CAD)",
    )

    return BusinessDataset(
        profile=profile,
        transactions=transactions,
        invoices=invoices,
        recurring_items=recurring_items,
    )


def _generate_contractor_dataset(as_of: date = AS_OF_DATE) -> BusinessDataset:
    rng = np.random.default_rng(202)
    start_date = as_of - timedelta(days=395)
    transactions: list[Transaction] = []
    invoices: list[Invoice] = []
    tx_idx = 1
    inv_idx = 1

    # Project-based clients: FinEdge Corp (~58% concentration)
    clients = [
        ("FinEdge Corp", True, 5600.0, 8200.0, 9),
        ("CivicData Labs", False, 2600.0, 3900.0, 7),
        ("Boreal Energy", False, 3100.0, 4500.0, 12),
    ]

    cur_month = date(start_date.year, start_date.month, 1)
    while cur_month <= as_of:
        for cname, is_big, low_amt, high_amt, mean_delay in clients:
            # Independent contractor bills milestone ~75% of months for FinEdge, ~40% for others
            prob = 0.78 if is_big else 0.42
            if rng.random() > prob:
                continue
            issue_dt = cur_month + timedelta(days=int(rng.integers(2, 20)))
            if issue_dt > as_of - timedelta(days=5):
                continue
            terms = 21 if is_big else 15
            due_dt = issue_dt + timedelta(days=terms)
            amt = round(float(rng.uniform(low_amt, high_amt)), 2)
            delay = int(round(rng.gamma(shape=2.0, scale=mean_delay / 2.0) - 1))
            paid_dt = due_dt + timedelta(days=delay)

            if paid_dt <= as_of:
                invoices.append(
                    Invoice(
                        id=f"CT-INV-{inv_idx:03d}",
                        client_name=cname,
                        issue_date=issue_dt,
                        due_date=due_dt,
                        amount=amt,
                        status="paid",
                        paid_date=paid_dt,
                        payment_terms_days=terms,
                        is_biggest_client=is_big,
                    )
                )
                transactions.append(
                    Transaction(
                        id=f"CT-TX-{tx_idx:04d}",
                        date=paid_dt,
                        description=f"Milestone payment - {cname} (CT-INV-{inv_idx:03d})",
                        amount=amt,
                        category="Consulting Fees",
                        counterparty=cname,
                        is_recurring=False,
                        transaction_type="income",
                    )
                )
                tx_idx += 1
                inv_idx += 1

        if cur_month.month == 12:
            cur_month = date(cur_month.year + 1, 1, 1)
        else:
            cur_month = date(cur_month.year, cur_month.month + 1, 1)

    # Open invoices
    invoices.extend(
        [
            Invoice(
                id=f"CT-INV-{inv_idx:03d}",
                client_name="FinEdge Corp",
                issue_date=as_of - timedelta(days=6),
                due_date=as_of + timedelta(days=15),  # Dec 10
                amount=11500.00,
                status="open",
                paid_date=None,
                payment_terms_days=21,
                is_biggest_client=True,
            ),
            Invoice(
                id=f"CT-INV-{inv_idx + 1:03d}",
                client_name="CivicData Labs",
                issue_date=as_of + timedelta(days=0),
                due_date=as_of + timedelta(days=27),  # Dec 22
                amount=4400.00,
                status="open",
                paid_date=None,
                payment_terms_days=27,
                is_biggest_client=False,
            ),
        ]
    )

    # Biweekly owner draw (last Nov 18 -> next Dec 2)
    draw_dt = as_of - timedelta(days=7)
    while draw_dt >= start_date:
        transactions.append(
            Transaction(
                id=f"CT-TX-{tx_idx:04d}",
                date=draw_dt,
                description="Owner Salary Draw",
                amount=-3200.00,
                category="Owner Compensation",
                counterparty="Alex Chen Personal",
                is_recurring=True,
                transaction_type="payroll",
            )
        )
        tx_idx += 1
        draw_dt -= timedelta(days=14)

    m_cur = date(start_date.year, start_date.month, 1)
    while m_cur <= as_of:
        transactions.append(
            Transaction(
                id=f"CT-TX-{tx_idx:04d}",
                date=m_cur,
                description="Co-working & Office Lease",
                amount=-950.00,
                category="Rent & Workspace",
                counterparty="Spaces Co-working",
                is_recurring=True,
                transaction_type="rent",
            )
        )
        tx_idx += 1

        if m_cur + timedelta(days=7) <= as_of:
            transactions.append(
                Transaction(
                    id=f"CT-TX-{tx_idx:04d}",
                    date=m_cur + timedelta(days=7),
                    description="Cloud Compute, AI & Dev Tools",
                    amount=-540.00,
                    category="Software & Discretionary",
                    counterparty="Cloud & SaaS",
                    is_recurring=True,
                    transaction_type="discretionary",
                )
            )
            tx_idx += 1

        if m_cur.month in (3, 6, 9) and m_cur + timedelta(days=19) <= as_of:
            transactions.append(
                Transaction(
                    id=f"CT-TX-{tx_idx:04d}",
                    date=m_cur + timedelta(days=19),
                    description="Quarterly Corporate Tax Installment",
                    amount=-4500.00,
                    category="Taxes",
                    counterparty="CRA",
                    is_recurring=True,
                    transaction_type="tax",
                )
            )
            tx_idx += 1

        if m_cur.month == 12:
            m_cur = date(m_cur.year + 1, 1, 1)
        else:
            m_cur = date(m_cur.year, m_cur.month + 1, 1)

    transactions.sort(key=lambda t: t.date)
    net_hist = sum(t.amount for t in transactions)
    target_current_cash = 8600.00
    opening_cash = round(target_current_cash - net_hist, 2)

    recurring_items = [
        RecurringItem(
            id="CT-REC-01",
            name="Owner Salary Draw",
            direction="outflow",
            amount=3200.00,
            cadence="biweekly",
            next_date=as_of + timedelta(days=7),  # Dec 2
            category="Owner Compensation",
            counterparty="Alex Chen Personal",
            is_discretionary=False,
            confidence=1.0,
        ),
        RecurringItem(
            id="CT-REC-02",
            name="Co-working Lease",
            direction="outflow",
            amount=950.00,
            cadence="monthly",
            next_date=date(2026, 12, 1),
            category="Rent & Workspace",
            counterparty="Spaces Co-working",
            is_discretionary=False,
            confidence=1.0,
        ),
        RecurringItem(
            id="CT-REC-03",
            name="Cloud, SaaS & Conferences (Discretionary)",
            direction="outflow",
            amount=680.00,
            cadence="monthly",
            next_date=date(2026, 12, 8),
            category="Software & Discretionary",
            counterparty="Cloud & SaaS",
            is_discretionary=True,
            confidence=1.0,
        ),
        RecurringItem(
            id="CT-REC-04",
            name="Quarterly Corporate Tax Installment",
            direction="outflow",
            amount=4600.00,
            cadence="quarterly",
            next_date=date(2026, 12, 20),
            category="Taxes",
            counterparty="CRA",
            is_discretionary=False,
            confidence=1.0,
        ),
    ]

    profile = BusinessProfile(
        id="contractor",
        name="Alex Chen Consulting",
        industry="Independent Contractor",
        description=(
            "Solo product & data engineering contractor in CAD. Lumpy milestone billing "
            "with ~58% concentration in FinEdge Corp and quarterly corporate tax obligations."
        ),
        currency="CAD",
        as_of_date=as_of,
        opening_cash_balance=opening_cash,
        default_minimum_reserve=4000.00,
        is_synthetic=True,
        data_source_label="Synthetic Demonstration Data (CAD)",
    )

    return BusinessDataset(
        profile=profile,
        transactions=transactions,
        invoices=invoices,
        recurring_items=recurring_items,
    )


def _generate_restaurant_dataset(as_of: date = AS_OF_DATE) -> BusinessDataset:
    rng = np.random.default_rng(303)
    start_date = as_of - timedelta(days=395)
    transactions: list[Transaction] = []
    invoices: list[Invoice] = []
    tx_idx = 1

    # Day of week multipliers (Mon=0..Sun=6): strong Thu-Sat, closed/slow Mon
    dow_mult = {0: 0.45, 1: 0.68, 2: 0.85, 3: 1.05, 4: 1.55, 5: 1.75, 6: 1.15}
    month_mult = {
        1: 0.76, 2: 0.82, 3: 0.92, 4: 1.00, 5: 1.12, 6: 1.22,
        7: 1.26, 8: 1.24, 9: 1.05, 10: 0.98, 11: 0.90, 12: 1.18,
    }

    d = start_date
    while d <= as_of:
        base_sales = 1140.0 * dow_mult[d.weekday()] * month_mult[d.month]
        daily_sales = round(max(240.0, float(rng.normal(base_sales, base_sales * 0.18))), 2)
        transactions.append(
            Transaction(
                id=f"RS-TX-{tx_idx:04d}",
                date=d,
                description=f"Daily POS Sales ({d.strftime('%a')})",
                amount=daily_sales,
                category="POS Sales",
                counterparty="Walk-in & Delivery Guests",
                is_recurring=False,
                transaction_type="income",
            )
        )
        tx_idx += 1

        # Weekly food & beverage suppliers every Tuesday
        if d.weekday() == 1:
            sup_amt = round(float(rng.normal(3150.0 * month_mult[d.month], 380.0)), 2)
            transactions.append(
                Transaction(
                    id=f"RS-TX-{tx_idx:04d}",
                    date=d,
                    description="Weekly Food & Beverage Suppliers",
                    amount=-sup_amt,
                    category="Food & Beverage COGS",
                    counterparty="Sysco & Local Farms",
                    is_recurring=True,
                    transaction_type="supplier",
                )
            )
            tx_idx += 1

        d += timedelta(days=1)

    # Biweekly payroll (last Nov 19 -> next Dec 3)
    p_dt = as_of - timedelta(days=6)
    while p_dt >= start_date:
        transactions.append(
            Transaction(
                id=f"RS-TX-{tx_idx:04d}",
                date=p_dt,
                description="Biweekly Kitchen & FOH Payroll",
                amount=-7850.00,
                category="Payroll",
                counterparty="Bistro Staff Payroll",
                is_recurring=True,
                transaction_type="payroll",
            )
        )
        tx_idx += 1
        p_dt -= timedelta(days=14)

    # Monthly rent, utilities, discretionary promo
    m_cur = date(start_date.year, start_date.month, 1)
    while m_cur <= as_of:
        transactions.append(
            Transaction(
                id=f"RS-TX-{tx_idx:04d}",
                date=m_cur,
                description="Commercial Kitchen & Dining Rent",
                amount=-5600.00,
                category="Rent & Facilities",
                counterparty="Saint-Laurent Holdings",
                is_recurring=True,
                transaction_type="rent",
            )
        )
        tx_idx += 1

        if m_cur + timedelta(days=11) <= as_of:
            transactions.append(
                Transaction(
                    id=f"RS-TX-{tx_idx:04d}",
                    date=m_cur + timedelta(days=11),
                    description="Utilities, Linen & Local Promo",
                    amount=-1450.00,
                    category="Operating & Marketing",
                    counterparty="Hydro & Vendors",
                    is_recurring=True,
                    transaction_type="discretionary",
                )
            )
            tx_idx += 1

        if m_cur.month == 12:
            m_cur = date(m_cur.year + 1, 1, 1)
        else:
            m_cur = date(m_cur.year, m_cur.month + 1, 1)

    # Historical & open corporate catering invoices (gives restaurant invoice support too)
    invoices.extend(
        [
            Invoice(
                id="RS-INV-001",
                client_name="Atelier Nord Corporate",
                issue_date=as_of - timedelta(days=62),
                due_date=as_of - timedelta(days=48),
                amount=3400.00,
                status="paid",
                paid_date=as_of - timedelta(days=41),
                payment_terms_days=14,
                is_biggest_client=True,
            ),
            Invoice(
                id="RS-INV-002",
                client_name="Montreal Design Week",
                issue_date=as_of - timedelta(days=110),
                due_date=as_of - timedelta(days=96),
                amount=2900.00,
                status="paid",
                paid_date=as_of - timedelta(days=93),
                payment_terms_days=14,
                is_biggest_client=False,
            ),
            Invoice(
                id="RS-INV-003",
                client_name="Atelier Nord Holiday Catering",
                issue_date=as_of - timedelta(days=5),
                due_date=as_of + timedelta(days=10),  # Dec 5
                amount=3600.00,
                status="open",
                paid_date=None,
                payment_terms_days=15,
                is_biggest_client=True,
            ),
        ]
    )

    transactions.sort(key=lambda t: t.date)
    net_hist = sum(t.amount for t in transactions)
    target_current_cash = 7800.00
    opening_cash = round(target_current_cash - net_hist, 2)

    recurring_items = [
        RecurringItem(
            id="RS-REC-01",
            name="Commercial Rent",
            direction="outflow",
            amount=5600.00,
            cadence="monthly",
            next_date=date(2026, 12, 1),
            category="Rent & Facilities",
            counterparty="Saint-Laurent Holdings",
            is_discretionary=False,
            confidence=1.0,
        ),
        RecurringItem(
            id="RS-REC-02",
            name="Biweekly Kitchen & FOH Payroll",
            direction="outflow",
            amount=7850.00,
            cadence="biweekly",
            next_date=as_of + timedelta(days=8),  # Dec 3
            category="Payroll",
            counterparty="Bistro Staff Payroll",
            is_discretionary=False,
            confidence=1.0,
        ),
        RecurringItem(
            id="RS-REC-03",
            name="Weekly Food & Beverage Suppliers",
            direction="outflow",
            amount=3150.00,
            cadence="weekly",
            next_date=as_of + timedelta(days=6),  # Dec 1 (Tuesday)
            category="Food & Beverage COGS",
            counterparty="Sysco & Local Farms",
            is_discretionary=False,
            confidence=0.95,
        ),
        RecurringItem(
            id="RS-REC-04",
            name="Local Marketing, Decor & Promo",
            direction="outflow",
            amount=950.00,
            cadence="monthly",
            next_date=date(2026, 12, 12),
            category="Discretionary Marketing",
            counterparty="Local Media & Decor",
            is_discretionary=True,
            confidence=1.0,
        ),
    ]

    profile = BusinessProfile(
        id="restaurant",
        name="Bistro Saint-Laurent",
        industry="Restaurant & Hospitality",
        description=(
            "45-seat neighbourhood bistro in CAD. Daily POS sales fluctuate sharply between "
            "weekdays, weekends, and winter/holiday seasonality alongside tight payroll & supplier cycles."
        ),
        currency="CAD",
        as_of_date=as_of,
        opening_cash_balance=opening_cash,
        default_minimum_reserve=5000.00,
        is_synthetic=True,
        data_source_label="Synthetic Demonstration Data (CAD)",
    )

    return BusinessDataset(
        profile=profile,
        transactions=transactions,
        invoices=invoices,
        recurring_items=recurring_items,
    )


def generate_all_synthetic_businesses(as_of: date = AS_OF_DATE) -> dict[str, BusinessDataset]:
    return {
        "agency": _generate_agency_dataset(as_of=as_of),
        "contractor": _generate_contractor_dataset(as_of=as_of),
        "restaurant": _generate_restaurant_dataset(as_of=as_of),
    }
