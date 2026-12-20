/* =========================================================================
   Roshni Assist - SQL Server schema
   Run this in SSMS before loading the CSVs from ./data

   All data is synthetic. No real customer records.
   ========================================================================= */

IF DB_ID('RoshniAssist') IS NULL
    CREATE DATABASE RoshniAssist;
GO

USE RoshniAssist;
GO

IF OBJECT_ID('dbo.payments', 'U')     IS NOT NULL DROP TABLE dbo.payments;
IF OBJECT_ID('dbo.bills', 'U')        IS NOT NULL DROP TABLE dbo.bills;
IF OBJECT_ID('dbo.complaints', 'U')   IS NOT NULL DROP TABLE dbo.complaints;
IF OBJECT_ID('dbo.customers', 'U')    IS NOT NULL DROP TABLE dbo.customers;
IF OBJECT_ID('dbo.outages', 'U')      IS NOT NULL DROP TABLE dbo.outages;
IF OBJECT_ID('dbo.tariff_slabs', 'U') IS NOT NULL DROP TABLE dbo.tariff_slabs;
GO

CREATE TABLE dbo.customers (
    customer_id        INT           NOT NULL PRIMARY KEY,
    account_number     VARCHAR(20)   NOT NULL UNIQUE,
    customer_name      NVARCHAR(120) NOT NULL,
    cnic_last4         CHAR(4)       NULL,
    mobile             VARCHAR(15)   NULL,
    address            NVARCHAR(250) NULL,
    area               NVARCHAR(80)  NOT NULL,
    connection_type    VARCHAR(30)   NOT NULL,
    sanctioned_load_kw INT           NOT NULL,
    meter_number       VARCHAR(20)   NOT NULL,
    connection_date    DATE          NOT NULL,
    account_status     VARCHAR(20)   NOT NULL
);
GO

CREATE TABLE dbo.bills (
    bill_id               INT          NOT NULL PRIMARY KEY,
    customer_id           INT          NOT NULL,
    billing_month         CHAR(7)      NOT NULL,   -- YYYY-MM
    previous_reading      INT          NOT NULL,
    current_reading       INT          NOT NULL,
    units_consumed        INT          NOT NULL,
    reading_date          DATE         NOT NULL,
    issue_date            DATE         NOT NULL,
    due_date              DATE         NOT NULL,
    energy_charges        DECIMAL(12,2) NOT NULL,
    fuel_price_adjustment DECIMAL(12,2) NOT NULL,
    fixed_charges         DECIMAL(12,2) NOT NULL,
    electricity_duty      DECIMAL(12,2) NOT NULL,
    tv_license_fee        DECIMAL(12,2) NOT NULL,
    sales_tax             DECIMAL(12,2) NOT NULL,
    current_charges       DECIMAL(12,2) NOT NULL,
    arrears               DECIMAL(12,2) NOT NULL,
    total_payable         DECIMAL(12,2) NOT NULL,
    payable_after_due_date DECIMAL(12,2) NOT NULL,
    bill_status           VARCHAR(20)  NOT NULL,
    remarks               NVARCHAR(200) NULL,
    CONSTRAINT fk_bills_customer FOREIGN KEY (customer_id)
        REFERENCES dbo.customers(customer_id)
);
GO

CREATE TABLE dbo.payments (
    payment_id      INT           NOT NULL PRIMARY KEY,
    bill_id         INT           NOT NULL,
    customer_id     INT           NOT NULL,
    payment_date    DATE          NOT NULL,
    amount_paid     DECIMAL(12,2) NOT NULL,
    payment_channel VARCHAR(40)   NOT NULL,
    transaction_ref VARCHAR(30)   NOT NULL,
    CONSTRAINT fk_payments_bill FOREIGN KEY (bill_id)
        REFERENCES dbo.bills(bill_id),
    CONSTRAINT fk_payments_customer FOREIGN KEY (customer_id)
        REFERENCES dbo.customers(customer_id)
);
GO

CREATE TABLE dbo.complaints (
    complaint_id        INT           NOT NULL PRIMARY KEY,
    customer_id         INT           NOT NULL,
    complaint_type      VARCHAR(50)   NOT NULL,
    description         NVARCHAR(300) NULL,
    filed_date          DATE          NOT NULL,
    priority            VARCHAR(20)   NOT NULL,
    complaint_status    VARCHAR(20)   NOT NULL,
    resolved_date       DATE          NULL,
    assigned_department VARCHAR(50)   NOT NULL,
    CONSTRAINT fk_complaints_customer FOREIGN KEY (customer_id)
        REFERENCES dbo.customers(customer_id)
);
GO

CREATE TABLE dbo.outages (
    outage_id            INT           NOT NULL PRIMARY KEY,
    area                 NVARCHAR(80)  NOT NULL,
    feeder_name          VARCHAR(30)   NOT NULL,
    outage_type          VARCHAR(40)   NOT NULL,
    start_time           DATETIME      NOT NULL,
    expected_restoration DATETIME      NOT NULL,
    actual_restoration   DATETIME      NULL,
    outage_status        VARCHAR(20)   NOT NULL,
    affected_customers   INT           NOT NULL,
    reason               NVARCHAR(200) NULL
);
GO

CREATE TABLE dbo.tariff_slabs (
    tariff_id       INT           NOT NULL PRIMARY KEY,
    connection_type VARCHAR(30)   NOT NULL,
    units_from      INT           NOT NULL,
    units_to        INT           NULL,   -- NULL means no upper bound
    rate_per_unit   DECIMAL(8,2)  NOT NULL
);
GO

/* Indexes the text-to-SQL agent will lean on ------------------------------ */

CREATE INDEX ix_bills_customer_month ON dbo.bills (customer_id, billing_month);
CREATE INDEX ix_bills_status         ON dbo.bills (bill_status);
CREATE INDEX ix_payments_customer    ON dbo.payments (customer_id);
CREATE INDEX ix_complaints_customer  ON dbo.complaints (customer_id, complaint_status);
CREATE INDEX ix_outages_area_status  ON dbo.outages (area, outage_status);
CREATE INDEX ix_customers_account    ON dbo.customers (account_number);
GO

/* -------------------------------------------------------------------------
   Loading the CSVs

   Option A, from SSMS:
     right click the database, Tasks, Import Flat File, one file at a time.
     Load in this order: customers, bills, payments, complaints,
     outages, tariff_slabs. The foreign keys will reject any other order.

   Option B, from Python:
     import pandas as pd, sqlalchemy as sa
     eng = sa.create_engine(
         "mssql+pyodbc://@localhost/RoshniAssist"
         "?driver=ODBC+Driver+17+for+SQL+Server&trusted_connection=yes")
     for t in ["customers","bills","payments","complaints","outages","tariff_slabs"]:
         pd.read_csv(f"data/{t}.csv", keep_default_na=False)\
           .to_sql(t, eng, if_exists="append", index=False)
   ------------------------------------------------------------------------- */
