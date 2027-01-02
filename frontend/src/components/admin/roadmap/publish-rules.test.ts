import { describe, expect, it } from "vitest";

import { publishIssues, sortBySection } from "./publish-rules";
import { mockAdminStages } from "@/test/fixtures/practice";

describe("publishIssues", () => {
  it("cho cùng kết quả với `publish_issues` của backend", () => {
    for (const stage of mockAdminStages) expect(publishIssues(stage)).toEqual(stage.publish_issues);
  });

  it("bài đọc chỉ có khoảng trắng là thiếu", () => {
    expect(publishIssues({ ...mockAdminStages[0], reading_en: " \n" }).map((issue) => issue.code)).toEqual(["MISSING_READING_EN"]);
  });
});

it("sortBySection xếp theo nhóm và giữ thứ tự trong nhóm", () => {
  const [a, b, , d] = mockAdminStages[0].items;
  expect(sortBySection([d, b, a])).toEqual([b, a, d]);
});
