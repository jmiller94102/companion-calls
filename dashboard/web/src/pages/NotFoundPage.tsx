import { Link } from "react-router-dom";
import { buttonVariants } from "@/components/ui/button";
import { QuietPageD } from "@/components/variants/d/QuietPageD";

export function NotFoundPage() {
  return (
    <QuietPageD
      eyebrow="Not found"
      title="This page is not here."
      subtitle="The address does not match a screen in the dashboard. Head back to Today, or see everyone in the community."
      testId="ledger-not-found-page"
      hero
    >
      <div className="mt-5 flex flex-wrap gap-2">
        <Link to="/today" className={buttonVariants({ size: "sm" })}>
          Today
        </Link>
        <Link to="/everyone" className={buttonVariants({ variant: "secondary", size: "sm" })}>
          Everyone
        </Link>
      </div>
    </QuietPageD>
  );
}
