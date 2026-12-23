import { test, expect } from "@playwright/test";

test.describe("HireLens v2.0 Full-Stack AI ATS E2E", () => {
  test("Journey 1: Interviewer RBAC Locks -> Switch to Hiring Manager & Live SSE", async ({
    page,
  }) => {
    await page.goto("/");

    // 1. Login as Staff Interviewer
    await page.getByTestId("demo-login-INTERVIEWER").click();
    await expect(page.getByTestId("user-role-badge")).toHaveText("INTERVIEWER");

    // Verify Interviewer cannot create jobs, upload CVs, or tune scoring weights
    await expect(page.getByTestId("new-job-btn")).toBeDisabled();
    await expect(page.getByTestId("upload-cv-btn")).toBeDisabled();
    await expect(page.getByTestId("toggle-weight-tuner-btn")).toBeDisabled();

    // Check Eval & Audit tab locks for Interviewer
    await page.getByTestId("tab-eval").click();
    await expect(page.getByTestId("run-eval-btn")).toBeDisabled();

    // 2. Switch Role to Hiring Manager & verify LIVE SSE connects
    await page.getByTestId("sign-out-btn").click();
    await page.getByTestId("demo-login-HIRING_MANAGER").click();
    await expect(page.getByTestId("user-role-badge")).toHaveText("HIRING_MANAGER");
    await expect(page.getByTestId("sse-status")).toContainText("LIVE SSE");
    await expect(page.getByTestId("upload-cv-btn")).toBeEnabled();
  });

  test("Journey 2: Upload CV -> Blind Screening PII Redaction -> ATS Stage FSM -> Anti-Fluff Rubric Interview", async ({
    page,
  }) => {
    await page.goto("/");
    await page.getByTestId("demo-login-HIRING_MANAGER").click();
    await expect(page.getByTestId("upload-cv-btn")).toBeEnabled();

    // 1. Upload new candidate CV via Paste Resume Text
    await page.getByTestId("upload-cv-btn").click();
    await page.getByTestId("upload-mode-text").click();
    await page.getByTestId("candidate-name-input").fill("Vu Thanh Long");
    await page.getByTestId("candidate-email-input").fill("thanhlong.vu@example.dev");
    await page.getByTestId("candidate-resume-textarea").fill(
      "Vu Thanh Long\nthanhlong.vu@example.dev | Ho Chi Minh City\n" +
        "Staff Platform Engineer (01/2020 - Present)\n" +
        "- Built Go microservices, PostgreSQL 16 partitions, Kubernetes EKS clusters, Redis Lua rate limiters, Docker, Kafka and gRPC.\n"
    );
    await page.getByTestId("submit-candidate-btn").click();
    await expect(page.getByTestId("detail-candidate-name")).toHaveText("Vu Thanh Long");

    // 2. Toggle Blind Screening Mode -> verify PII redacted to Candidate #...
    await page.getByTestId("blind-mode-toggle").click();
    await expect(page.getByTestId("detail-candidate-name")).toContainText("Candidate #");
    await expect(page.getByTestId("detail-candidate-email")).toHaveText(
      "redacted@blind.hirelens"
    );
    // Toggle Blind Mode back OFF
    await page.getByTestId("blind-mode-toggle").click();
    await expect(page.getByTestId("detail-candidate-name")).toHaveText("Vu Thanh Long");

    // 3. Advance ATS Pipeline Stage NEW -> SCREENING -> INTERVIEW
    await expect(page.getByTestId("detail-candidate-stage")).toHaveText("NEW");
    await page.getByTestId("transition-to-SCREENING").click();
    await expect(page.getByTestId("detail-candidate-stage")).toHaveText("SCREENING");
    await page.getByTestId("transition-to-INTERVIEW").click();
    await expect(page.getByTestId("detail-candidate-stage")).toHaveText("INTERVIEW");

    // 4. Start & Grade Rubric Interview with Strong Engineering Answers -> STRONG HIRE + Lock
    await page.getByTestId("tab-interview").click();
    await page.getByTestId("start-interview-btn").click();
    await page.getByTestId("fill-strong-answers-btn").click();
    await page.getByTestId("submit-interview-btn").click();
    await expect(page.getByTestId("rubric-scorecard")).toBeVisible();
    await expect(page.getByTestId("rubric-decision-badge")).toContainText("STRONG HIRE");
    await expect(page.getByTestId("submit-interview-btn")).toBeDisabled();
  });

  test("Journey 3: Custom Weight Tuning -> Side-by-Side Compare -> Golden-Set AI Eval & Audit Trail", async ({
    page,
  }) => {
    await page.goto("/");
    await page.getByTestId("demo-login-HIRING_MANAGER").click();
    await expect(page.getByTestId("toggle-weight-tuner-btn")).toBeEnabled();

    // 1. Tune Scoring Weights (60/20/10/10)
    await page.getByTestId("toggle-weight-tuner-btn").click();
    await page.getByTestId("weight-input-must_have").fill("60");
    await page.getByTestId("weight-input-hybrid_rrf").fill("20");
    await page.getByTestId("weight-input-experience").fill("10");
    await page.getByTestId("weight-input-nice_to_have").fill("10");
    await page.getByTestId("save-weights-btn").click();
    await expect(page.getByTestId("notice-banner")).toContainText(
      "Scoring weights updated (60/20/10/10)"
    );

    // 2. Compare first 2 candidates side-by-side
    const checkboxes = page.locator('input[data-testid^="compare-check-"]');
    await checkboxes.nth(0).check();
    await checkboxes.nth(1).check();
    await page.getByTestId("tab-compare").click();
    await expect(page.getByTestId("compare-matrix")).toBeVisible();
    await expect(page.getByTestId("compare-matrix")).toContainText("Top Fit");

    // 3. Run Golden-Set AI Eval Benchmark & Verify Governance Audit Trail
    await page.getByTestId("tab-eval").click();
    await page.getByTestId("run-eval-btn").click();
    await expect(page.getByTestId("eval-results-card")).toBeVisible();
    await expect(page.getByTestId("eval-hybrid-mrr")).toContainText("1.000");
    await expect(page.getByTestId("eval-recall-3")).toContainText("100.0%");

    const auditList = page.getByTestId("audit-log-list");
    await expect(auditList).toContainText("EVAL_BENCHMARK_RUN");
    await expect(auditList).toContainText("WEIGHTS_UPDATED");
    await expect(auditList).toContainText("INTERVIEW_GRADED");
    await expect(auditList).toContainText("STAGE_TRANSITION");
  });
});
