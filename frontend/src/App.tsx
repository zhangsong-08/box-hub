import { Routes, Route, Navigate } from "react-router-dom";
import Layout from "@/layouts/Layout";
import StandaloneLayout from "@/layouts/StandaloneLayout";
import Home from "@/pages/Home";
import Category from "@/pages/Category";
import AdminPage from "@/pages/AdminPage";
import TasksPage from "@/pages/TasksPage";
import SettingsPage from "@/pages/SettingsPage";
import DocsPage from "@/pages/DocsPage";
import SharePage from "@/pages/SharePage";
import NoRefreshGuard from "@/components/NoRefreshGuard";

function App() {
  return (
    <>
      <NoRefreshGuard />
      <Routes>
        {/* 公开分享页：无需登录、无侧栏 */}
        <Route path="/s/:token" element={<SharePage />} />

        <Route element={<Layout />}>
          <Route path="/" element={<Home />} />
          {/* 固定路由必须放在 :category 通配路由之前，否则会被错误解析为分类名 */}
          <Route path="/tasks" element={<TasksPage />} />
          <Route path="/settings" element={<SettingsPage />} />
          <Route path="/docs" element={<DocsPage />} />
          {/* 文件工具 / 系统工具仅通过独立页访问，旧地址重定向到 standalone */}
          <Route path="/files" element={<Navigate to="/standalone/files" replace />} />
          <Route path="/files/:toolId" element={<Navigate to="/standalone/files/:toolId" replace />} />
          <Route path="/system" element={<Navigate to="/standalone/system" replace />} />
          <Route path="/system/:toolId" element={<Navigate to="/standalone/system/:toolId" replace />} />
          <Route path=":category" element={<Category />} />
          <Route path=":category/:toolId" element={<Category />} />
          <Route path="/admin/*" element={<AdminPage />} />
        </Route>

        {/* 独立访问页：文件工具 / 系统工具（无侧栏导航，仅通过独立地址进入） */}
        <Route element={<StandaloneLayout />}>
          <Route path="/standalone/:category" element={<Category />} />
          <Route path="/standalone/:category/:toolId" element={<Category />} />
        </Route>
      </Routes>
    </>
  );
}

export default App;
