# The container quick analyses run in (tools/card_exec.sh). Built on NVIDIA's RAPIDS notebook image for the
# Spark's ARM CPU and its GPU (FutureHouse's Finch image is x86 only).
# Build:  docker build -t coscientist-analyst:2026-12 tools/analyst-image
# The exact versions are frozen inside the image: Python in /opt/conda/versions.txt, R in /opt/conda/versions-r.txt.
# Each result names the image tag.
FROM nvcr.io/nvidia/rapidsai/notebooks:25.10-cuda13-py3.13

# Python, in the image's base environment beside RAPIDS.
RUN pip install --no-cache-dir scanpy anndata pydeseq2 GEOparse h5py papermill \
 && pip freeze > /opt/conda/versions.txt

# R and Bioconductor in their own environment, so Bioconductor's version pins cannot disturb the RAPIDS
# Python. Only R and Rscript are put on the PATH; the IR kernel lets a notebook be written in R.
RUN mamba create -n r -y --override-channels -c conda-forge -c bioconda \
      r-base r-irkernel r-biocmanager r-data.table r-tidyverse r-igraph r-matrixeqtl r-nmf r-seurat \
      bioconductor-deseq2 bioconductor-apeglm bioconductor-limma bioconductor-edger bioconductor-sva \
      bioconductor-fgsea bioconductor-geoquery bioconductor-biomart bioconductor-org.hs.eg.db \
      bioconductor-singlecellexperiment \
 && /opt/conda/envs/r/bin/R -q -e 'IRkernel::installspec(name = "ir", displayname = "R", user = FALSE, prefix = "/opt/conda")' \
 && mamba list -n r > /opt/conda/versions-r.txt \
 && mamba clean -afy
USER root
RUN ln -s /opt/conda/envs/r/bin/R /usr/local/bin/R && ln -s /opt/conda/envs/r/bin/Rscript /usr/local/bin/Rscript
USER rapids
