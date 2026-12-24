from rest_framework.pagination import PageNumberPagination


class StandardPagination(PageNumberPagination):
    """Pages of 50 rows by default (1.51), or 5 to 100 (?page=2&page_size=20)."""

    page_size = 50
    page_size_query_param = "page_size"
    max_page_size = 100
