import { Route, Routes } from "react-router-dom";
import Layout from "./components/Layout";
import Pult from "./pages/Pult";
import Transactions from "./pages/Transactions";
import Accounts from "./pages/Accounts";
import ImportC24 from "./pages/ImportC24";
import Debts from "./pages/Debts";
import Investments from "./pages/Investments";
import Overview from "./pages/Overview";
import Settings from "./pages/Settings";

export default function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route path="/" element={<Pult />} />
        <Route path="/transactions" element={<Transactions />} />
        <Route path="/accounts" element={<Accounts />} />
        <Route path="/import" element={<ImportC24 />} />
        <Route path="/debts" element={<Debts />} />
        <Route path="/investments" element={<Investments />} />
        <Route path="/overview" element={<Overview />} />
        <Route path="/settings" element={<Settings />} />
      </Route>
    </Routes>
  );
}
