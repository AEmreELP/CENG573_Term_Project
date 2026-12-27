import { Route, Routes } from "react-router-dom";
import { Guard, MainLayout, SideLayout } from "./layouts/Layouts";
import * as account from "./pages/Account";
import * as admin from "./pages/Admin";
import { ForgotPassword, Login, Register, ResetPassword, VerifyEmail } from "./pages/Auth";
import { CartPage, CheckoutPage, MockPay, PaymentResult, PayPage } from "./pages/Checkout";
import { Contact, NotFound, Privacy, Terms } from "./pages/Static";
import { Catalog, Home, ProductDetail } from "./pages/Storefront";
import * as root from "./pages/SuperAdmin";

const accountLinks: [string, string][] = [
  ["/account", "Overview"], ["/account/profile", "Personal information"], ["/account/security", "Password & security"],
  ["/account/sessions", "Active sessions"], ["/account/addresses", "Addresses"], ["/account/orders", "Orders"],
  ["/account/invoices", "Invoices"], ["/account/wishlist", "Wishlist"], ["/account/reviews", "My reviews"],
  ["/account/returns", "Returns"], ["/account/refunds", "Refunds"], ["/account/support", "Support"], ["/account/notifications", "Notifications"],
];
const adminLinks: [string, string, string][] = [
  ["/admin", "Dashboard", "dashboard:view"], ["/admin/products", "Products", "products:manage"], ["/admin/categories", "Categories", "products:manage"],
  ["/admin/inventory", "Inventory", "inventory:manage"], ["/admin/customers", "Customers", "users:read"], ["/admin/orders", "Orders", "orders:read"],
  ["/admin/payments", "Payments", "payments:read"], ["/admin/refunds", "Refunds", "payments:read"], ["/admin/returns", "Returns", "returns:manage"],
  ["/admin/coupons", "Coupons", "coupons:manage"], ["/admin/promotions", "Promotions", "coupons:manage"], ["/admin/reviews", "Reviews", "reviews:moderate"],
  ["/admin/tickets", "Support tickets", "support:manage"], ["/admin/reports", "Reports & data", "reports:export"], ["/admin/logs", "Operational logs", "logs:view"],
];
const rootLinks: [string, string][] = [
  ["/superadmin", "Overview"], ["/superadmin/admins", "Administrators"], ["/superadmin/roles", "Roles & permissions"], ["/superadmin/users", "User accounts"],
  ["/superadmin/settings", "Settings"], ["/superadmin/integrations", "Integrations"], ["/superadmin/sessions", "Sessions"], ["/superadmin/audit", "Audit log"],
];

export default function App() {
  return (
    <Routes>
      <Route element={<MainLayout />}>
        <Route index element={<Home />} />
        <Route path="products" element={<Catalog />} />
        <Route path="search" element={<Catalog />} />
        <Route path="category/:slug" element={<Catalog />} />
        <Route path="products/:slug" element={<ProductDetail />} />
        <Route path="cart" element={<CartPage />} />
        <Route path="login" element={<Login />} />
        <Route path="register" element={<Register />} />
        <Route path="forgot-password" element={<ForgotPassword />} />
        <Route path="reset-password" element={<ResetPassword />} />
        <Route path="verify-email" element={<VerifyEmail />} />
        <Route path="contact" element={<Contact />} />
        <Route path="privacy" element={<Privacy />} />
        <Route path="terms" element={<Terms />} />
        <Route element={<Guard />}>
          <Route path="checkout" element={<CheckoutPage />} />
          <Route path="pay/:orderId" element={<PayPage />} />
          <Route path="mock-pay/:paymentId" element={<MockPay />} />
          <Route path="payment/success" element={<PaymentResult ok />} />
          <Route path="payment/failure" element={<PaymentResult ok={false} />} />
          <Route path="account" element={<SideLayout title="My account" links={accountLinks} />}>
            <Route index element={<account.Overview />} />
            <Route path="profile" element={<account.Profile />} />
            <Route path="security" element={<account.Security />} />
            <Route path="sessions" element={<account.Sessions />} />
            <Route path="addresses" element={<account.Addresses />} />
            <Route path="orders" element={<account.Orders />} />
            <Route path="orders/:id" element={<account.OrderDetail />} />
            <Route path="invoices" element={<account.Invoices />} />
            <Route path="wishlist" element={<account.Wishlist />} />
            <Route path="reviews" element={<account.MyReviews />} />
            <Route path="returns" element={<account.Returns />} />
            <Route path="refunds" element={<account.Refunds />} />
            <Route path="support" element={<account.Support />} />
            <Route path="support/:id" element={<account.TicketDetail />} />
            <Route path="notifications" element={<account.Preferences />} />
          </Route>
        </Route>
        <Route element={<Guard permission="dashboard:view" />}>
          <Route path="admin" element={<SideLayout title="Administration" links={adminLinks} />}>
            <Route index element={<admin.AdminDashboard />} />
            <Route path="products" element={<admin.AdminProducts />} />
            <Route path="categories" element={<admin.AdminCategories />} />
            <Route path="inventory" element={<admin.AdminInventory />} />
            <Route path="customers" element={<admin.AdminCustomers />} />
            <Route path="orders" element={<admin.AdminOrders />} />
            <Route path="orders/:id" element={<admin.AdminOrderDetail />} />
            <Route path="payments" element={<admin.AdminPayments />} />
            <Route path="refunds" element={<admin.AdminRefunds />} />
            <Route path="returns" element={<admin.AdminReturns />} />
            <Route path="coupons" element={<admin.AdminCoupons />} />
            <Route path="promotions" element={<admin.AdminPromotions />} />
            <Route path="reviews" element={<admin.AdminReviews />} />
            <Route path="tickets" element={<admin.AdminTickets />} />
            <Route path="reports" element={<admin.AdminReports />} />
            <Route path="logs" element={<admin.AdminLogs />} />
          </Route>
        </Route>
        <Route element={<Guard role="super_admin" />}>
          <Route path="superadmin" element={<SideLayout title="Super admin" links={rootLinks} />}>
            <Route index element={<root.SuperDashboard />} />
            <Route path="admins" element={<root.Admins />} />
            <Route path="roles" element={<root.Roles />} />
            <Route path="users" element={<root.AllUsers />} />
            <Route path="settings" element={<root.Settings />} />
            <Route path="integrations" element={<root.Integrations />} />
            <Route path="sessions" element={<root.AllSessions />} />
            <Route path="audit" element={<root.AuditLogs />} />
          </Route>
        </Route>
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  );
}
