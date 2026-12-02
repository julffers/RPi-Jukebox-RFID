import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import {
  Alert,
  Button,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  FormControlLabel,
  Radio,
  RadioGroup,
  TextField,
} from '@mui/material';

import {
  createLibraryFolder,
  deleteLibraryEntries,
  translateLibraryError,
  uploadLibraryFile,
} from '../../../../utils/library-api';

// File names the playlist generator decodes, same as in Version 2
export const STREAM_FILES = {
  stream: 'livestream.txt',
  podcast: 'podcast.txt',
};

export const parseUrls = (text) => text
  .split(/\s+/)
  .map((url) => url.trim())
  .filter(Boolean);

const isWebUrl = (url) => {
  try {
    const { protocol } = new URL(url);
    return protocol === 'http:' || protocol === 'https:';
  }
  catch {
    return false;
  }
};

const AddStreamDialog = ({
  folder,
  onClose,
  onCreated,
  open,
}) => {
  const { t } = useTranslation();
  const [kind, setKind] = useState('stream');
  const [name, setName] = useState('');
  const [urls, setUrls] = useState('');
  const [error, setError] = useState('');
  const [isSaving, setIsSaving] = useState(false);

  const reset = () => {
    setKind('stream');
    setName('');
    setUrls('');
    setError('');
  };

  const close = () => {
    if (isSaving) return;
    reset();
    onClose();
  };

  const save = async (event) => {
    event.preventDefault();
    const trimmedName = name.trim();
    const urlList = parseUrls(urls);
    if (!trimmedName || urlList.length === 0) return;
    if (!urlList.every(isWebUrl)) {
      setError(t('library.folders.streams.invalid-url'));
      return;
    }

    setError('');
    setIsSaving(true);
    let createdPath = null;
    let created = false;
    try {
      const { path } = await createLibraryFolder(folder, trimmedName);
      createdPath = path;
      const file = new File([`${urlList.join('\n')}\n`], STREAM_FILES[kind], { type: 'text/plain' });
      await uploadLibraryFile({ folder: path, file });
      created = true;
    }
    catch (requestError) {
      setError(translateLibraryError(t, requestError));
      // Do not leave an empty folder behind that would play nothing
      if (createdPath) {
        try {
          await deleteLibraryEntries([createdPath]);
        }
        catch {
          // The error above is what the user needs to see
        }
      }
    }
    finally {
      setIsSaving(false);
    }
    if (created) {
      reset();
      onCreated();
    }
  };

  return (
    <Dialog fullWidth maxWidth="sm" onClose={close} open={open}>
      <form onSubmit={save}>
        <DialogTitle>{t('library.folders.streams.title')}</DialogTitle>
        <DialogContent>
          {error && <Alert severity="error" sx={{ marginBottom: 2 }}>{error}</Alert>}
          <RadioGroup
            aria-label={t('library.folders.streams.kind')}
            name="stream-kind"
            onChange={(event) => setKind(event.target.value)}
            row
            value={kind}
          >
            <FormControlLabel
              control={<Radio />}
              disabled={isSaving}
              label={t('library.folders.streams.stream')}
              sx={{ minHeight: 44 }}
              value="stream"
            />
            <FormControlLabel
              control={<Radio />}
              disabled={isSaving}
              label={t('library.folders.streams.podcast')}
              sx={{ minHeight: 44 }}
              value="podcast"
            />
          </RadioGroup>
          <TextField
            autoFocus
            disabled={isSaving}
            fullWidth
            label={t('library.folders.streams.name')}
            margin="dense"
            onChange={(event) => setName(event.target.value)}
            required
            slotProps={{
              htmlInput: { maxLength: 255 },
            }}
            value={name}
          />
          <TextField
            disabled={isSaving}
            fullWidth
            helperText={t(`library.folders.streams.url-help-${kind}`)}
            label={t('library.folders.streams.url')}
            margin="dense"
            minRows={2}
            multiline
            onChange={(event) => setUrls(event.target.value)}
            required
            value={urls}
          />
        </DialogContent>
        <DialogActions>
          <Button disabled={isSaving} onClick={close} sx={{ minHeight: 44 }}>
            {t('general.buttons.cancel')}
          </Button>
          <Button disabled={isSaving} sx={{ minHeight: 44 }} type="submit" variant="contained">
            {t('library.folders.streams.create')}
          </Button>
        </DialogActions>
      </form>
    </Dialog>
  );
};

export default AddStreamDialog;
