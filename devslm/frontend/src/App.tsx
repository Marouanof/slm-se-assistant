import { Navigate, Route, Routes } from "react-router-dom";
import { Shell } from "./components/Shell";
import Dashboard from "./screens/Dashboard";
import CodeAnalysis from "./screens/CodeAnalysis";
import Agents from "./screens/Agents";
import Tests from "./screens/Tests";
import Models from "./screens/Models";
import Evaluation from "./screens/Evaluation";
import DevOps from "./screens/DevOps";
import Security from "./screens/Security";

export default function App() {
  return (
    <Routes>
      <Route element={<Shell />}>
        <Route path="/" element={<Navigate to="/dashboard" replace />} />
        <Route path="/dashboard" element={<Dashboard />} />
        <Route path="/code" element={<CodeAnalysis />} />
        <Route path="/agents" element={<Agents />} />
        <Route path="/tests" element={<Tests />} />
        <Route path="/models" element={<Models />} />
        <Route path="/evaluation" element={<Evaluation />} />
        <Route path="/devops" element={<DevOps />} />
        <Route path="/security" element={<Security />} />
        <Route path="*" element={<Navigate to="/dashboard" replace />} />
      </Route>
    </Routes>
  );
}
