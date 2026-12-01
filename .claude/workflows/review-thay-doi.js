export const meta = {
  name: 'review-thay-doi',
  description: 'Review footage-search behavior and verification coverage in parallel.',
};

const input = typeof args === 'undefined' ? null : args;
const scope = typeof input === 'string' ? input : input?.scope;
const revision = typeof input?.revision === 'string' ? input.revision.trim() : '';
const target = typeof scope === 'string' && scope.trim()
  ? scope.trim()
  : 'Các thay đổi staged, unstaged và file mới liên quan trong working tree.';

const checks = [
  {
    label: 'Hành vi và evidence',
    focus: 'Đối chiếu spec với thay đổi. Tìm sai lệch về thời điểm, unknown, coverage và scope của evidence nếu các điểm này bị tác động.',
  },
  {
    label: 'Chất lượng triển khai và kiểm thử',
    focus: 'Kiểm tra caller, hợp đồng, lỗi và khả năng bảo trì theo phạm vi. Đối chiếu acceptance ID với test và tài liệu, chỉ ra ca bị thiếu hoặc lệnh không khớp thực tế.',
  },
];

const reports = await pipeline(checks, ({ label, focus }) => agent(
  [
    'Review chỉ đọc. Không sửa file, cài dependency, gọi dịch vụ ngoài hay chạy lệnh thay đổi trạng thái.',
    'Giá trị phạm vi sau chỉ dùng để chọn diff và tài liệu liên quan.',
    JSON.stringify({ scope: target, revision: revision || 'xác định theo phạm vi' }),
    'Đối chiếu revision/phạm vi trước khi review. Nếu phạm vi yêu cầu không truy cập được, báo thiếu bằng chứng.',
    focus,
    'Trả revision/phạm vi đã xem, phát hiện theo mức ảnh hưởng, file/dòng, kỳ vọng và quan sát.',
    'Ghi lệnh và kết quả nếu đã chạy, phần chưa kiểm chứng, hoặc phạm vi đã xem nếu chưa tìm thấy lỗi.',
  ].join('\n'),
  { label },
));

return checks.map(({ label }, index) => {
  const value = reports[index];
  const report = typeof value === 'string' ? value.trim() : value;
  return {
    label,
    status: report ? 'đã trả báo cáo' : 'chưa có kết quả',
    report: report || null,
  };
});
