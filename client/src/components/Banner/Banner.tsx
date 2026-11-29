const Banner = () => {
    return (
        <div className="flex flex-col items-center justify-center gap-1 bg-[#9dbeb7] sm:flex-row sm:gap-8 md:px-8">
            <a href="https://db-ip.com" target="_blank" rel="noopener noreferrer" className="text-xs inline-flex min-h-11 items-center underline underline-offset-4 hover:text-stone-900 focus-visible:outline-2 focus-visible:outline-offset-4">
                IP Geolocation by DB-IP
            </a>
        </div>
    );
};

export default Banner;