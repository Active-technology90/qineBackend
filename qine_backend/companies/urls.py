# companies/urls.py
from django.urls import path
from . import views

urlpatterns = [
    # Categories (public)
    path("categories/", views.CategoryListView.as_view(), name="category-list"),
    path("categories/<slug:slug>/", views.CategoryDetailView.as_view(), name="category-detail"),

    # Sub-categories (public)
    path("subcategories/", views.SubCategoryListView.as_view(), name="subcategory-list"),
    path("subcategories/<slug:slug>/", views.SubCategoryDetailView.as_view(), name="subcategory-detail"),

    # Head companies (umbrella grouping)
    path("headcompanies/", views.HeadCompanyListView.as_view(), name="headcompany-list"),
    # NOTE: keep the branches route above the <slug> detail route below.
    path("headcompanies/<int:head_id>/branches/", views.HeadCompanyBranchesView.as_view(), name="headcompany-branches"),
    path("headcompanies/<slug:slug>/", views.HeadCompanyDetailView.as_view(), name="headcompany-detail"),

    # Companies
    path("companies/", views.CompanyListView.as_view(), name="company-list"),
    # NOTE: keep the static "grouped" route above the <slug> detail route below.
    path("companies/grouped/", views.CompanyGroupedListView.as_view(), name="company-grouped"),
    path("companies/areas/", views.CompanyAreasListView.as_view(), name="company-areas"),
    path("companies/<slug:slug>/", views.CompanyDetailView.as_view(), name="company-detail"),
    path("companies/<slug:slug>/minimum-order-total/", views.CompanyMinimumOrderView.as_view(), name="company-minimum-order"),
    path("companies/<slug:slug>/staff/", views.CompanyUserListView.as_view(), name="company-users"),
    path("companies/<slug:slug>/staff/onboard/", views.CompanyStaffOnboardView.as_view(), name="company-staff-onboard"),
    path("companies/<slug:slug>/staff/<int:user_pk>/", views.CompanyUserDetailView.as_view(), name="company-user-detail"),
]
