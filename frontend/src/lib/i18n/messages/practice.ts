/** Bản dịch của khu luyện tập (sinh viên). Cấu trúc giống dictionary.ts: key phẳng "a.b.c" → { vi, en }. */
export const practiceMessages = {
  "nav.practice": { vi: "Luyện tập", en: "Practice" },

  "practice.stage": { vi: "Chặng", en: "Stage" },
  "practice.history": { vi: "Lịch sử luyện tập", en: "Practice History" },

  "practice.status.locked": { vi: "Chưa mở", en: "Locked" },
  "practice.status.unlocked": { vi: "Đang mở", en: "Unlocked" },
  "practice.status.passed": { vi: "Đã qua", en: "Passed" },

  "practice.section.practice": { vi: "Luyện tay", en: "Practice" },
  "practice.section.apply": { vi: "Vận dụng", en: "Apply" },
  "practice.section.challenge": { vi: "Thử thách", en: "Challenge" },

  "practice.hint.show": { vi: "Hiện gợi ý", en: "Show hint" },
  "practice.hint.hide": { vi: "Ẩn gợi ý", en: "Hide hint" },

  // Dùng chung giữa các trang
  "practice.stageName": { vi: "Chặng {number}: {title}", en: "Stage {number}: {title}" },
  "practice.unlockHint": { vi: "Qua chặng {number}: {title} để mở.", en: "Pass stage {number}: {title} to unlock." },
  "practice.unlockHintFallback": { vi: "Hãy qua chặng liền trước để mở chặng này.", en: "Pass the previous stage to unlock this one." },
  "practice.continue": { vi: "Tiếp tục", en: "Continue" },
  "practice.backToRoadmap": { vi: "Về lộ trình", en: "Back to roadmap" },
  "practice.requiredProgress": { vi: "Bài bắt buộc đã giải", en: "Required problems solved" },
  "practice.applyProgress": { vi: "Vận dụng {solved}/{total}", en: "Apply {solved}/{total}" },
  "practice.solved": { vi: "Đã giải", en: "Solved" },
  "practice.unsolved": { vi: "Chưa giải", en: "Not solved" },
  "practice.skipped": { vi: "Đã vượt chặng bằng bài Vận dụng", en: "Skipped ahead with Apply problems" },

  // Trang lộ trình
  "practice.roadmap.title": { vi: "Lộ trình luyện tập", en: "Practice roadmap" },
  "practice.roadmap.desc": {
    vi: "Đi qua từng chặng để nắm chắc cấu trúc dữ liệu và giải thuật. Kết quả ở đây không tính vào điểm môn học.",
    en: "Work through the stages to master data structures and algorithms. Nothing here affects your course grades.",
  },
  "practice.roadmap.map": { vi: "Bản đồ lộ trình", en: "Roadmap" },
  "practice.roadmap.loading": { vi: "Đang tải lộ trình", en: "Loading roadmap" },
  "practice.roadmap.passedCount": { vi: "Đã qua {passed}/{total} chặng", en: "{passed}/{total} stages passed" },
  "practice.roadmap.youAreHere": { vi: "Bạn đang ở đây", en: "You are here" },
  "practice.roadmap.remainingApply": {
    vi: "Còn {required} bài bắt buộc (ít nhất {apply} bài Vận dụng) là hoàn thành chặng, hoặc {skip} bài Vận dụng là vượt chặng.",
    en: "To complete this stage: {required} more required (at least {apply} Apply). To skip ahead: {skip} more Apply.",
  },
  "practice.roadmap.remaining": {
    vi: "Còn {required} bài bắt buộc là hoàn thành chặng, hoặc {skip} bài Vận dụng là vượt chặng.",
    en: "To complete this stage: {required} more required. To skip ahead: {skip} more Apply.",
  },
  "practice.roadmap.doneTitle": { vi: "Chúc mừng, bạn đã qua hết lộ trình!", en: "Congratulations, you passed every stage!" },
  "practice.roadmap.doneDesc": {
    vi: "Các chặng bên dưới vẫn mở: xem lại bài đọc, làm nốt bài còn lại hoặc thử sức với bài Thử thách.",
    en: "Every stage below stays open: revisit the readings, finish what is left or take on the Challenge problems.",
  },
  "practice.roadmap.emptyTitle": { vi: "Lộ trình đang được chuẩn bị", en: "The roadmap is being prepared" },
  "practice.roadmap.emptyDesc": {
    vi: "Chưa có chặng nào được công bố. Hãy quay lại sau nhé.",
    en: "No stages have been published yet. Please check back later.",
  },

  // Trang chặng
  "practice.stage.loading": { vi: "Đang tải chặng", en: "Loading stage" },
  "practice.stage.reading": { vi: "Bài đọc", en: "Reading" },
  "practice.stage.noReading": { vi: "Chặng này chưa có bài đọc.", en: "This stage has no reading yet." },
  "practice.stage.rules": { vi: "Cách qua chặng", en: "How to pass" },
  "practice.stage.rulesDesc": { vi: "Chỉ cần đạt một trong hai cách.", en: "Either way works." },
  "practice.stage.complete": { vi: "Hoàn thành", en: "Complete" },
  "practice.stage.completeRule": {
    vi: "Đúng ít nhất {needed}/{total} bài bắt buộc (80%), trong đó có ít nhất 2 bài Vận dụng.",
    en: "Solve at least {needed}/{total} required problems (80%), including at least 2 Apply problems.",
  },
  "practice.stage.skip": { vi: "Vượt chặng", en: "Skip ahead" },
  "practice.stage.skipRule": {
    vi: "Đúng 3 bài Vận dụng là qua chặng, không cần làm Luyện tay.",
    en: "Solve 3 Apply problems to pass without doing the Practice ones.",
  },
  "practice.stage.challengeNote": { vi: "Bài Thử thách không bắt buộc.", en: "Challenge problems are optional." },
  "practice.stage.nextProblem": { vi: "Làm bài tiếp theo", en: "Solve the next problem" },
  "practice.stage.toProblems": { vi: "Xem danh sách bài", en: "Jump to problems" },
  "practice.stage.optional": { vi: "Không bắt buộc", en: "Optional" },
  "practice.stage.lockedTitle": { vi: "Chặng này chưa mở", en: "This stage is locked" },
  "practice.stage.notFound": { vi: "Không tìm thấy chặng", en: "Stage not found" },
  "practice.stage.notFoundDesc": {
    vi: "Chặng này không tồn tại hoặc không còn được công bố.",
    en: "This stage does not exist or is no longer published.",
  },

  // Trang làm bài
  "practice.problem.complexity": { vi: "Độ phức tạp", en: "Complexity" },
  "practice.problem.notFound": { vi: "Không mở được bài này", en: "This problem is not available" },
  "practice.problem.notFoundDesc": {
    vi: "Bài không tồn tại hoặc thuộc chặng bạn chưa mở.",
    en: "It does not exist or belongs to a stage you have not unlocked.",
  },
  "practice.problem.backToStage": { vi: "Về danh sách bài của chặng", en: "Back to the stage problems" },
  "practice.regrade": { vi: "Chấm lại", en: "Grade again" },
  "practice.regradeHint": {
    vi: "Hệ thống chấm gặp lỗi, không phải do code của bạn.",
    en: "The grading system failed. This was not caused by your code.",
  },

  "practice.slowGrading": {
    vi: "Máy chấm đang chậm hơn bình thường. Bài của bạn đã được lưu và sẽ tự chấm tiếp, bạn có thể rời trang này.",
    en: "Grading is slower than usual. Your submission is saved and will be graded automatically, so you can leave this page.",
  },
  "practice.viewSubmission": { vi: "Xem chi tiết bài nộp", en: "View submission details" },

  // Vừa qua chặng
  "practice.passed.title": { vi: "Bạn đã qua chặng {number}: {title}!", en: "You passed stage {number}: {title}!" },
  "practice.passed.nextReady": { vi: "Chặng kế đã mở.", en: "The next stage is unlocked." },
  "practice.passed.allDone": { vi: "Bạn đã qua hết các chặng của lộ trình.", en: "You have passed every stage of the roadmap." },
  "practice.passed.goNext": { vi: "Sang chặng {number}: {title}", en: "Go to stage {number}: {title}" },

  // Lịch sử
  "practice.history.desc": {
    vi: "Các bài bạn đã nộp ở khu luyện tập, mới nhất trước.",
    en: "Everything you submitted in practice, newest first.",
  },
  "practice.history.emptyTitle": { vi: "Bạn chưa luyện bài nào", en: "You have not practiced yet" },
  "practice.history.emptyDesc": { vi: "Nộp bài đầu tiên trong lộ trình, kết quả sẽ hiện ở đây.", en: "Submit your first roadmap problem and the result will show up here." },
  "practice.history.openRoadmap": { vi: "Mở lộ trình", en: "Open the roadmap" },
  "practice.history.pagination": { vi: "Phân trang", en: "Pagination" },
  "practice.history.page": { vi: "Trang {page}/{total}", en: "Page {page}/{total}" },
  "practice.history.prev": { vi: "Trang trước", en: "Previous page" },
  "practice.history.next": { vi: "Trang sau", en: "Next page" },
  "practice.history.emptyPage": { vi: "Trang này không có bài nộp", en: "This page has no submissions" },
  "practice.history.firstPage": { vi: "Về trang đầu", en: "Go to the first page" },
  "practice.history.tryAgain": { vi: "Làm lại bài này", en: "Try this problem again" },
  "practice.history.testcasesChanged": {
    vi: "Testcase của đề đã thay đổi sau lần nộp này, nên chỉ hiện tổng số test đạt lúc chấm.",
    en: "This problem's test cases have changed since you submitted, so only the total passed at grading time is shown.",
  },
  "practice.history.notFound": { vi: "Không tìm thấy bài nộp", en: "Submission not found" },
  "practice.history.notFoundDesc": { vi: "Bài nộp không tồn tại hoặc không phải của bạn.", en: "It does not exist or is not yours." },

  // Lửa cá nhân và bài hôm nay. Key `.one`/`.other`: chọn theo `count === 1`.
  "practice.streak.title": { vi: "Lửa của bạn", en: "Your streak" },
  "practice.streak.days.one": { vi: "{count} ngày", en: "{count} day" },
  "practice.streak.days.other": { vi: "{count} ngày", en: "{count} days" },
  "practice.streak.longest.one": { vi: "Kỷ lục: {count} ngày", en: "Longest: {count} day" },
  "practice.streak.longest.other": { vi: "Kỷ lục: {count} ngày", en: "Longest: {count} days" },
  "practice.streak.freezes": { vi: "Lượt đóng băng còn lại: {count}/{total}", en: "Freezes left: {count}/{total}" },
  "practice.streak.freezesHint": { vi: "Lỡ một ngày sẽ tự dùng một lượt. Lượt được làm mới mỗi tháng.", en: "A missed day uses one automatically. They reset every month." },
  "practice.streak.unlit": { vi: "Chưa thắp lửa", en: "Not lit yet" },
  "practice.streak.unlitHint": { vi: "Giải đúng bài hôm nay hoặc một bài mới bất kỳ để giữ chuỗi nhé.", en: "Solve today's problem or any new one to keep your streak." },
  "practice.streak.startHint": { vi: "Giải đúng bài hôm nay hoặc một bài mới bất kỳ để bắt đầu chuỗi nhé.", en: "Solve today's problem or any new one to start a streak." },
  "practice.streak.lit": { vi: "Đã thắp lửa hôm nay", en: "Lit for today" },
  "practice.streak.litHint": { vi: "Hẹn bạn ngày mai nhé!", en: "See you tomorrow!" },
  "practice.streak.grading": { vi: "Bài của bạn đang được chấm. Bạn không bị mất lửa trong lúc chờ.", en: "Your submission is being graded. You won't lose your streak while you wait." },
  "practice.streak.failed": { vi: "Máy chấm gặp lỗi, không phải do bạn, nên bạn chưa bị mất lửa. Hãy chấm lại bài luyện tập, hoặc báo giảng viên nếu là bài trên lớp.", en: "The judge failed, not you, so you haven't lost your streak. Regrade the practice submission, or tell your teacher if it is a class assignment." },
  "practice.streak.failedLink": { vi: "Tới lịch sử để chấm lại", en: "Regrade from your history" },
  "practice.streak.calendar": { vi: "30 ngày gần đây", en: "Last 30 days" },
  "practice.streak.calendarDay": { vi: "{date}: {status}", en: "{date}: {status}" },
  "practice.streak.calendarToday": { vi: "Hôm nay", en: "Today" },
  "practice.streak.status.lit": { vi: "Có lửa", en: "Lit" },
  "practice.streak.status.frozen": { vi: "Đóng băng", en: "Frozen" },
  "practice.streak.status.pending": { vi: "Đang chờ chấm", en: "Awaiting grading" },
  "practice.streak.status.none": { vi: "Không có lửa", en: "Not lit" },
  "practice.today.title": { vi: "Bài hôm nay", en: "Today's problem" },
  "practice.today.source.stage": { vi: "Bài tiếp theo trong chặng bạn đang học.", en: "The next problem in your current stage." },
  "practice.today.source.extra": { vi: "Bài làm thêm ở chặng bạn đã mở.", en: "An extra problem from a stage you unlocked." },
  "practice.today.source.bank": { vi: "Bài mới từ ngân hàng đề, vừa sức bạn.", en: "A new problem from the bank, matched to your level." },
  "practice.today.source.review": { vi: "Ôn lại một bài bạn đã giải.", en: "Review a problem you solved before." },
  "practice.today.solve": { vi: "Làm bài", en: "Solve it" },
  "practice.today.done": { vi: "Bạn đã xong bài hôm nay", en: "You finished today's problem" },
  "practice.today.toRoadmap": { vi: "Tới lộ trình", en: "Go to the roadmap" },
  "practice.today.emptyTitle": { vi: "Hôm nay chưa có bài", en: "No problem for today" },
  "practice.today.emptyDesc": { vi: "Chưa có bài phù hợp để giao cho bạn. Hãy quay lại sau nhé.", en: "There is no suitable problem for you yet. Please check back later." },
  "practice.today.loading": { vi: "Đang tải bài hôm nay", en: "Loading today's problem" },
  "practice.today.staleError": { vi: "Chưa cập nhật được, thông tin có thể đã cũ.", en: "Couldn't refresh, this may be out of date." },
  "practice.today.loadError": { vi: "Không tải được lửa và bài hôm nay.", en: "Couldn't load your streak and today's problem." },
  "practice.streakLit.title": { vi: "Bạn vừa thắp lửa!", en: "You lit your streak!" },
  "practice.streakLit.milestone": { vi: "Cột mốc {count} ngày, lửa đã tiến hoá!", en: "{count}-day milestone, your flame evolved!" },
  "practice.streakLit.label": { vi: "ngày giữ lửa!", en: "day streak!" },
  "practice.streakLit.firstDay": { vi: "Ngọn lửa đầu tiên! Mai quay lại để giữ lửa nhé.", en: "Your first flame! Come back tomorrow to keep it going." },
  "practice.streakLit.keepGoing": { vi: "Giỏi lắm! Mai quay lại để lửa không tắt nhé.", en: "Nice work! Come back tomorrow to keep the flame alive." },
  "practice.streakLit.continue": { vi: "Tiếp tục", en: "Continue" },
  "practice.streakLit.days.one": { vi: "Chuỗi của bạn: {count} ngày.", en: "Your streak is now {count} day." },
  "practice.streakLit.days.other": { vi: "Chuỗi của bạn: {count} ngày.", en: "Your streak is now {count} days." },
};
