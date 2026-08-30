import { useNavigate } from "react-router-dom";

export default function ProductCard({ product }) {
  const navigate = useNavigate();

  return (
    <div className="bg-slate-800 border border-slate-700 rounded-2xl p-6">

      <div className="mb-5">
        <div className="text-sm text-blue-400 mb-2">
          {product.brand}
        </div>

        <h3 className="text-xl font-semibold">
          {product.name}
        </h3>

        <p className="text-slate-400 mt-2 text-sm">
          {product.description}
        </p>
      </div>

      <div className="flex items-end justify-between">

        <div>
          <p className="text-sm text-slate-400">
            Original Price
          </p>

          <p className="text-2xl font-bold">
            ₹{product.price}
          </p>
        </div>

        <button
          type="button"
          onClick={() => {
            console.log("Haggle clicked:", product.id);
            navigate(`/negotiate/${product.id}`);
          }}
          className="bg-blue-600 hover:bg-blue-700 px-5 py-2.5 rounded-xl font-semibold transition"
        >
          Haggle
        </button>

      </div>

    </div>
  );
}