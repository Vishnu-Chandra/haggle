import { useEffect, useState } from "react";
import api from "../services/api";
import ProductCard from "../components/ProductCard";

export default function Home() {

  const [products, setProducts] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {

    const fetchProducts = async () => {

      try {

        const response = await api.get("/products/");

        setProducts(response.data);

      } catch (err) {

        console.error(err);

        setError(
          "Unable to load products. Is the backend running?"
        );

      } finally {

        setLoading(false);

      }
    };

    fetchProducts();

  }, []);

  return (
    <div className="min-h-screen bg-slate-950 text-white">

      {/* Hero */}

      <section className="max-w-6xl mx-auto px-6 pt-16 pb-12">

        <div className="max-w-3xl">

          <p className="text-blue-400 font-semibold mb-3">
            AI-NATIVE COMMERCE
          </p>

          <h1 className="text-5xl font-bold tracking-tight">
            Don't just buy.
            <span className="text-blue-400">
              {" "}Haggle.
            </span>
          </h1>

          <p className="text-slate-400 text-lg mt-5">
            Let AI agents discover products, negotiate
            personalized prices, and complete transactions
            securely.
          </p>

        </div>

      </section>


      {/* Products */}

      <section className="max-w-6xl mx-auto px-6 pb-20">

        <div className="flex items-center justify-between mb-6">

          <div>

            <h2 className="text-2xl font-bold">
              Available Products
            </h2>

            <p className="text-slate-400 mt-1">
              Choose a product and let your buyer agent negotiate.
            </p>

          </div>

          <span className="text-sm text-slate-500">
            {products.length} products
          </span>

        </div>


        {loading && (

          <div className="text-slate-400">
            Loading products...
          </div>

        )}


        {error && (

          <div className="bg-red-950 border border-red-800 text-red-300 rounded-xl p-4">
            {error}
          </div>

        )}


        {!loading && !error && products.length === 0 && (

          <div className="text-slate-400">
            No products available.
          </div>

        )}


        {!loading && !error && products.length > 0 && (

          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">

            {products.map((product) => (

              <ProductCard
                key={product.id}
                product={product}
              />

            ))}

          </div>

        )}

      </section>

    </div>
  );
}
