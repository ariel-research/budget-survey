-- Migration: Add Direct Issue Symmetry Survey
-- Date: 2026-12-02

START TRANSACTION;

INSERT INTO surveys (
    story_code,
    active,
    pair_generation_config
)
SELECT
    'government_budget_4_subjects',
    TRUE,
    JSON_OBJECT(
        'strategy', 'direct_issue_symmetry_test',
        'params', JSON_OBJECT('num_pairs', 12)
    )
WHERE EXISTS (
    SELECT 1
    FROM stories
    WHERE code = 'government_budget_4_subjects'
)
AND NOT EXISTS (
    SELECT 1
    FROM surveys
    WHERE story_code = 'government_budget_4_subjects'
      AND JSON_UNQUOTE(
          JSON_EXTRACT(
              pair_generation_config,
              '$.strategy'
          )
      ) = 'direct_issue_symmetry_test'
);

COMMIT;