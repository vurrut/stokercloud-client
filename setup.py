import setuptools

with open("README.md", "r", encoding="utf-8") as fh:
    long_description = fh.read()

setuptools.setup(
    name="stokercloud",  # Note: changed from stokercloud-client to stokercloud for import
    version="1.0.0",  # Updated version
    author="vurrut",
    author_email="calvoredondo@gmail.com",
    description="Python stokercloud client for V2 API",
    long_description=long_description,
    long_description_content_type="text/markdown",
    url="https://github.com/vurrut/stokercloud-client",
    classifiers=[
        "Programming Language :: Python :: 3",
        "License :: OSI Approved :: MIT License",
        "Operating System :: OS Independent",
    ],
    package_dir={"": "src"},
    packages=setuptools.find_packages(where="src"),
    python_requires=">=3.11",  # Updated to match Home Assistant requirements
    install_requires=[
        "aiohttp>=3.8.0",  # Added required dependency
    ],
    tests_require=['pytest'],
)