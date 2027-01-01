class Refused(Exception):
    """Something Koi won't do, with a sentence the page can show. more: other fields for the page."""
    def __init__(self, status, sentence, **more): super().__init__(sentence); self.status, self.more = status, more
