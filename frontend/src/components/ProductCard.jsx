import { useNavigate } from "react-router-dom";

export default function ProductCard({ product }) {
  const navigate = useNavigate();

  return (
    <div className="bg-slate-900 border border-slate-800 hover:border-slate-700 rounded-2xl p-6 flex flex-col justify-between transition shadow-md">
      <div className="mb-5">
        {product.brand && (
          <div className="text-xs font-bold text-blue-400 mb-1.5 uppercase tracking-wider">
            {product.brand}
          </div>
        )}

        <h3
          onClick={() => navigate(`/products/${product.id}`)}
          className="text-xl font-bold text-white hover:text-blue-300 cursor-pointer transition"
        >
          {product.name}
        </h3>

        {product.description && (
          <p className="text-slate-400 mt-2 text-sm line-clamp-2">
            {product.description}
          </p>
        )}
      </div>

      <div>
        <div className="mb-4">
          <p className="text-xs text-slate-400 uppercase tracking-wider font-medium">
            Listed Price
          </p>
          <p className="text-2xl font-black text-white">
            ₹{parseFloat(product.price).toFixed(2)}
          </p>
        </div>

        {/* Dual Actions: View Details and Haggle */}
        <div className="grid grid-cols-2 gap-2.5">
          <button
            type="button"
            onClick={() => navigate(`/products/${product.id}`)}
            className="bg-slate-800 hover:bg-slate-700 border border-slate-700 text-slate-200 py-2.5 px-3 rounded-xl font-semibold text-sm transition text-center"
          >
            View Details
          </button>

          <button
            type="button"
            onClick={() => navigate(`/negotiate/${product.id}`)}
            className="bg-blue-600 hover:bg-blue-500 text-white py-2.5 px-3 rounded-xl font-bold text-sm transition text-center shadow-md shadow-blue-900/20"
          >
            Haggle
          </button>
        </div>
      </div>
    </div>
  );
}