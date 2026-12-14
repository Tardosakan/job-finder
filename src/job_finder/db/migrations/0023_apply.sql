-- One-tap apply (docs/plan-one-tap-apply.md). The route chosen by hand for a liked job
-- (NULL: the app picks it from the ad), and the account's apply details, typed once
-- and copied into employers' forms (free text, as the person would write them).
ALTER TABLE decisions ADD COLUMN apply_route TEXT
    CHECK (apply_route IN ('email', 'quick', 'form'));
ALTER TABLE profiles ADD COLUMN apply_salary TEXT NOT NULL DEFAULT '';
ALTER TABLE profiles ADD COLUMN apply_start TEXT NOT NULL DEFAULT '';
ALTER TABLE profiles ADD COLUMN apply_sign_off TEXT NOT NULL DEFAULT '';
