"""A rectangle on one published upload, in normalized video coordinates."""

from pydantic import BaseModel, ConfigDict, Field


class StaleRegion(ValueError):
    """The clip preview and observations no longer refer to the same run."""


class SearchRegion(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    run_id: str = Field(min_length=1, max_length=100)
    left: float
    top: float
    right: float
    bottom: float

    def check_clip(self, clips):
        # Reject non-finite coordinates without echoing them in a JSON validation error.
        if not (0 <= self.left < self.right <= 1 and 0 <= self.top < self.bottom <= 1):
            raise ValueError("Hãy vẽ lại vùng có chiều rộng và chiều cao dương bên trong ảnh.")
        if len(clips) != 1:
            raise ValueError("Hãy chọn đúng một video đã nạp để khoanh vùng.")
        if clips[0]["published_run"] != self.run_id:
            raise StaleRegion("Video đã thay đổi. Hãy tải lại ảnh và vẽ lại vùng tìm kiếm.")

    def contains(self, point):
        # Allow roundoff when the average of two decimal coordinates is on a border.
        x, y = point
        eps = 1e-12
        return (self.left - eps <= x <= self.right + eps and
                self.top - eps <= y <= self.bottom + eps)
