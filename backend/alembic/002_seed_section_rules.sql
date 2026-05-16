-- ============================================================================
-- FY 2025-26 TDS Section Rules Seed
-- Rates reflect Finance Act 2024 amendments effective 01-Apr-2025
-- VERIFY against latest CBDT circulars before production use
-- ============================================================================

INSERT INTO tds_section_rule
(fy, section_code, description, nature_of_payment, rate_with_pan, rate_without_pan,
 threshold_single, threshold_aggregate, applies_to_individual, form_type, effective_from, notes)
VALUES
-- Salaries
('2025-26', '192', 'Salary', 'Salary to employees',
 0.00, 0.00, NULL, NULL, true, '24Q', '2025-04-01',
 'Slab rates apply; 0 here as placeholder — computed per employee'),

-- Interest (non-securities)
('2025-26', '194A', 'Interest other than on securities', 'Interest on FD, loans, etc.',
 10.00, 20.00, 5000.00, NULL, true, '26Q', '2025-04-01',
 'Threshold 50000 for senior citizens with banks'),

-- Contractors
('2025-26', '194C', 'Payment to contractors (individual/HUF)', 'Works contract — individual/HUF',
 1.00, 20.00, 30000.00, 100000.00, true, '26Q', '2025-04-01',
 'Single payment threshold 30k, aggregate 1L'),
('2025-26', '194C', 'Payment to contractors (others)', 'Works contract — non-individual',
 2.00, 20.00, 30000.00, 100000.00, false, '26Q', '2025-04-01',
 NULL),

-- Commission / Brokerage
('2025-26', '194H', 'Commission or brokerage', 'Commission/brokerage',
 2.00, 20.00, 20000.00, NULL, true, '26Q', '2025-04-01',
 'Reduced from 5%% to 2%% w.e.f. 01-Oct-2024; threshold raised from 15k to 20k'),

-- Rent
('2025-26', '194I', 'Rent — plant & machinery', 'Rent on P&M',
 2.00, 20.00, NULL, 240000.00, true, '26Q', '2025-04-01',
 'Annual aggregate threshold 2.4L'),
('2025-26', '194IB', 'Rent by individual/HUF (non-business)', 'Rent above 50k/month',
 2.00, 20.00, 50000.00, NULL, true, '26Q', '2025-04-01',
 'Reduced from 5%% to 2%% w.e.f. 01-Oct-2024'),

-- Professional / Technical
('2025-26', '194J', 'Fees for professional services', 'Professional fees',
 10.00, 20.00, 30000.00, NULL, true, '26Q', '2025-04-01',
 NULL),
('2025-26', '194J', 'Fees for technical services', 'Technical fees',
 2.00, 20.00, 30000.00, NULL, true, '26Q', '2025-04-01',
 'Reduced rate for FTS / call centre / royalty for film distribution'),

-- Purchase of goods
('2025-26', '194Q', 'Purchase of goods', 'TDS on goods purchase > 50L',
 0.10, 5.00, NULL, 5000000.00, true, '26Q', '2025-04-01',
 'Buyer with turnover > 10cr; applies on amount exceeding 50L'),

-- Cash withdrawal
('2025-26', '194N', 'Cash withdrawal', 'Cash withdrawal above 1cr',
 2.00, 20.00, NULL, 10000000.00, true, '26Q', '2025-04-01',
 '5%% if non-filer of returns'),

-- Dividend
('2025-26', '194', 'Dividend', 'Dividend to resident shareholder',
 10.00, 20.00, 10000.00, NULL, true, '26Q', '2025-04-01',
 NULL),

-- Insurance commission
('2025-26', '194D', 'Insurance commission', 'Insurance commission',
 2.00, 20.00, 20000.00, NULL, true, '26Q', '2025-04-01',
 'Reduced from 5%% to 2%% w.e.f. 01-Apr-2025; threshold raised from 15k to 20k'),

-- Winnings
('2025-26', '194B', 'Winnings from lottery/games', 'Lottery, crossword, etc.',
 30.00, 30.00, 10000.00, NULL, true, '26Q', '2025-04-01',
 'Threshold revised — applies per transaction > 10k'),

-- Payment to non-residents (27Q)
('2025-26', '195', 'Payment to non-residents', 'Payments to NR (other income)',
 20.00, 20.00, NULL, NULL, true, '27Q', '2025-04-01',
 'Rate depends on nature of payment + applicable DTAA');
