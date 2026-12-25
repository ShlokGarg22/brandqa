"use client";

export type RecommendationReview = {status:string; reason:string; rule_areas?:string[]; method?:string};

export function RecommendationText({text, review, evidenceReview, validation}: {
  text:string; review?:RecommendationReview; evidenceReview?:{status:string;reason:string}; validation?:string;
}) {
  if (!text) return null;
  const held = evidenceReview || (review && review.status !== "compatible" ? review : undefined);
  if (held) return <div className="held-recommendation">
    <b>{held.status === "conflict" ? "Blocked by brand guidelines" : "Recommendation needs review"}</b>
    <p>{held.reason}</p>
    {review?.rule_areas?.length ? <small>Rule areas: {review.rule_areas.map(x=>x.replaceAll("_"," ")).join(", ")}</small> : null}
    <details><summary>Original proposal</summary><p>{text}</p></details>
  </div>;
  return <div className="technique-action"><strong>Suggested improvement</strong><p>{text}</p>
    {review?.status === "compatible" && <small>Checked against supplied brand rules. {review.reason}</small>}
    {validation && <small><b>How to validate:</b> {validation}</small>}
  </div>;
}
